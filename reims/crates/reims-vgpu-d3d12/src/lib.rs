// SPDX-License-Identifier: GPL-3.0-or-later
//! Reims D3D12: headless wire-v3 Host. Use the real device for the BAR, control
//! lane, queue rings, grants, ordering, notifications and context teardown.
use parking_lot::Mutex;
use reims_vgpu_graphics::{
    CompleteAnswer, CompletionPoster, Device, FixedScreen, Host, Mode, REGION_SIZE,
    ops::{blit::*, *},
    region::Region,
    wire::*,
};
use std::{
    collections::{HashMap, HashSet},
    ffi::{CStr, c_char, c_void},
    ptr,
    sync::Arc,
};
use zerocopy::{FromBytes, FromZeros, IntoBytes};

type Interrupt = unsafe extern "C" fn(*mut c_void, u32);
const MAX: u64 = 256 << 20;
unsafe extern "C" {
    fn d3d_blit(device: *mut c_void, input: *const u8, value: u8, dst: *mut u8, n: usize) -> bool;
}

#[derive(Clone, Copy, Debug, PartialEq)]
struct Span {
    offset: u64,
    len: u64,
}
impl Span {
    fn range(self, start: u64, len: u64) -> Option<Self> {
        if len == 0 || start.checked_add(len)? > self.len {
            return None;
        }
        Some(Self {
            offset: self.offset.checked_add(start)?,
            len,
        })
    }
}

#[derive(Default)]
struct Objects {
    // None until an encoder has completed a fence update.
    fences: HashMap<u64, Option<u64>>,
    addresses: HashMap<u64, u64>,
    heaps: HashMap<u64, Span>,
    buffers: HashMap<u64, Span>,
}
fn context(id: u64) -> u32 {
    (id >> RGFX_CONTEXT_OBJ_ID_SHIFT) as u32
}
fn record<T: FromBytes>(bytes: &[u8]) -> Option<T> {
    T::read_from_bytes(bytes).ok()
}
fn prefix<T: FromBytes>(bytes: &[u8]) -> Option<T> {
    T::read_from_prefix(bytes).ok().map(|p| p.0)
}
fn event<T>(kind: u32, seqno: u64) -> RgfxMsgHeader {
    RgfxMsgHeader {
        r#type: kind,
        size: size_of::<T>() as u32,
        seqno,
    }
}

enum Blit {
    Update(u64),
    Fill(Span, u8),
    Copy(Span, Span),
}
impl Objects {
    fn control(&mut self, region: &Region, kind: u32, msg: &[u8]) -> Option<()> {
        let (id, span, options, heap) = match kind {
            RGFX_CMD_OBJECT_DESTROY => {
                let m = record::<RgfxObjectDestroy>(msg)?;
                self.fences.remove(&m.obj_id);
                self.addresses.remove(&m.obj_id);
                self.heaps.remove(&m.obj_id);
                self.buffers.remove(&m.obj_id);
                return Some(());
            }
            RGFX_CMD_FENCE_CREATE => {
                let id = record::<RgfxObjectCreate>(msg)?.obj_id;
                if id == 0
                    || self.fences.contains_key(&id)
                    || self.heaps.contains_key(&id)
                    || self.buffers.contains_key(&id)
                {
                    return None;
                }
                self.fences.insert(id, None);
                return Some(());
            }
            RGFX_CMD_HEAP_OVER_HOST_MEMORY => {
                let m = record::<RgfxHeapOverHostMemory>(msg)?;
                (
                    m.obj_id,
                    Span {
                        offset: m.region_offset,
                        len: m.size_bytes,
                    },
                    m.options,
                    true,
                )
            }
            RGFX_CMD_BUFFER_OVER_HOST_MEMORY => {
                let m = record::<RgfxBufferOverHostMemory>(msg)?;
                (
                    m.obj_id,
                    Span {
                        offset: m.region_offset,
                        len: m.length,
                    },
                    m.options,
                    false,
                )
            }
            RGFX_CMD_BUFFER_AT_OFFSET => {
                let m = record::<RgfxBufferAtOffset>(msg)?;
                if context(m.obj_id) != context(m.heap_obj_id) {
                    return None;
                }
                (
                    m.obj_id,
                    self.heaps.get(&m.heap_obj_id)?.range(m.offset, m.length)?,
                    m.options,
                    false,
                )
            }
            _ => return None,
        };
        if id == 0
            || options & 0xf0 != 0
            || span.len == 0
            || span.len > MAX
            || !region.held_by(context(id), span.offset, span.len)
            || self.fences.contains_key(&id)
            || self.buffers.contains_key(&id)
            || self.heaps.contains_key(&id)
        {
            return None;
        }
        if heap {
            self.heaps.insert(id, span);
        } else {
            if kind == RGFX_CMD_BUFFER_OVER_HOST_MEMORY {
                // Guest virtual addresses only. Use a disjoint 1 GiB BAR aperture
                // below the guest allocator; never expose pointers or a native GPU VA.
                let addr = record::<RgfxBufferOverHostMemory>(msg)?.gpu_address;
                let address = if addr == 0 {
                    RGFX_CONTEXT_VA_BASE - REGION_SIZE + span.offset
                } else {
                    addr
                };
                self.addresses.insert(id, address);
            }
            self.buffers.insert(id, span);
        }
        Some(())
    }

    // Validate the complete stream before any GPU submission. Never silently
    // skip an unsupported encoder or resolve a buffer in a different context.
    fn decode(&self, queue: u64, mut ops: &[u8]) -> Option<Vec<Blit>> {
        let ctx = context(queue);
        let mut pending = HashSet::new();
        let resource = |id| {
            if context(id) == ctx {
                self.buffers.get(&id)
            } else {
                None
            }
        };
        let mut commands = Vec::new();
        let mut open = false;
        while !ops.is_empty() {
            let h = prefix::<RgfxOpHeader>(ops)?;
            let n = h.len as usize;
            if n < 8 || !n.is_multiple_of(8) || n > ops.len() || h.flags != 0 {
                return None;
            }
            let body = &ops[8..n];
            match h.tag {
                RGFX_OP_GUEST_TIMES if !open => {
                    record::<RgfxOpGuestTimes>(body)?;
                }
                RGFX_OP_ENCODER_BEGIN_BLIT if !open && body.is_empty() => open = true,
                RGFX_OP_ENCODER_END if open && body.is_empty() => open = false,
                RGFX_OP_BLIT_UPDATE_FENCE | RGFX_OP_BLIT_WAIT_FOR_FENCE if open => {
                    let id = record::<u64>(body)?;
                    if context(id) != ctx || !self.fences.contains_key(&id) {
                        return None;
                    }
                    if h.tag == RGFX_OP_BLIT_UPDATE_FENCE {
                        pending.insert(id);
                        commands.push(Blit::Update(id));
                    } else if !pending.contains(&id) && self.fences.get(&id)? != &Some(queue) {
                        // No implicit success for a missing or cross-queue signal.
                        return None;
                    }
                }
                RGFX_OP_BLIT_FILL_BUFFER if open => {
                    let b = record::<RgfxBlitOpFillBuffer>(body)?;
                    let span =
                        resource(b.buffer_obj_id)?.range(b.range_location, b.range_length)?;
                    commands.push(Blit::Fill(span, b.value));
                }
                RGFX_OP_BLIT_COPY_BUFFER_TO_BUFFER if open => {
                    let b = record::<RgfxBlitOpCopyBufferToBuffer>(body)?;
                    let src = resource(b.source_buffer_obj_id)?.range(b.source_offset, b.size)?;
                    let dst = resource(b.destination_buffer_obj_id)?
                        .range(b.destination_offset, b.size)?;
                    commands.push(Blit::Copy(src, dst));
                }
                _ => {
                    eprintln!("reims-d3d12: rejected op={:#x} bytes={n}", h.tag);
                    return None;
                }
            }
            ops = &ops[n..];
        }
        (!open).then_some(commands)
    }
}

struct D3D12Platform {
    region: Arc<Region>,
    objects: Mutex<Objects>,
    gpu: usize,
    irq: Interrupt,
    owner: usize,
}
impl D3D12Platform {
    fn submit(&self, queue: u64, cb: &RgfxCommandBuffer, ops: &[u8]) -> Option<()> {
        if queue != cb.queue_obj_id || cb.op_bytes != ops.len() as u64 {
            return None;
        }
        let ctx = context(queue);
        // One physical queue. Keep object bindings alive through the readback.
        let mut objects = self.objects.lock();
        let commands = objects.decode(queue, ops)?;
        for command in commands {
            let (span, input, value) = match command {
                // The physical queue is synchronous: a preceding operation's
                // fence and readback are complete before publishing this update.
                Blit::Update(id) => {
                    *objects.fences.get_mut(&id)? = Some(queue);
                    eprintln!("reims-d3d12: updateFence={id:#x} queue={queue:#x}");
                    continue;
                }
                Blit::Fill(out, v) => (out, None, v),
                Blit::Copy(src, out) => (
                    out,
                    Some(self.region.read_held(ctx, src.offset, src.len as usize)?),
                    0,
                ),
            };
            if !self.region.held_by(ctx, span.offset, span.len) {
                return None;
            }
            let mut output = Vec::<u8>::new();
            output.try_reserve_exact(span.len as usize).ok()?;
            output.resize(span.len as usize, 0);
            let src = input.as_ref().map_or(ptr::null(), |b| b.as_ptr());
            // SAFETY: the C++ device lives for this process. The mutex above
            // serializes its queue. Both slices are valid until the fence retires.
            let ok = unsafe {
                d3d_blit(
                    self.gpu as *mut _,
                    src,
                    value,
                    output.as_mut_ptr(),
                    output.len(),
                )
            };
            if !ok || !self.region.write_held(ctx, span.offset, &output) {
                return None;
            }
        }
        Some(())
    }
}
impl Host for D3D12Platform {
    fn raise_interrupt(&self, vector: u32) {
        // SAFETY: gpu-host owns this callback and its context until process exit.
        unsafe { (self.irq)(self.owner as *mut _, vector) };
    }
    fn stage3_message(&self, poster: &CompletionPoster, msg: &[u8]) {
        let Some(h) = prefix::<RgfxMsgHeader>(msg) else {
            return;
        };
        let kind = h.r#type;
        if let Some(q) = poster.queue_obj_id() {
            // The ring layer creates/destroys queue handles and answers ring 0.
            if matches!(kind, RGFX_CMD_QUEUE_CREATE | RGFX_CMD_OBJECT_DESTROY) {
                return;
            }
            let cb = prefix::<RgfxCommandBuffer>(msg).unwrap_or_default();
            let ok = kind == RGFX_CMD_COMMAND_BUFFER
                && h.size as usize == msg.len()
                && msg
                    .get(size_of::<RgfxCommandBuffer>()..)
                    .is_some_and(|b| self.submit(q, &cb, b).is_some());
            eprintln!(
                "reims-d3d12: queue={q:#x} seq={} op_bytes={} complete={ok}",
                h.seqno, cb.op_bytes
            );
            let reply = RgfxCbComplete {
                header: event::<RgfxCbComplete>(RGFX_EVT_CB_COMPLETE, h.seqno),
                cb_obj_id: cb.cb_obj_id,
                status: if ok { RGFX_CB_OK } else { RGFX_CB_INTERNAL },
                error_code: if ok { 0 } else { 1 },
                ..Default::default()
            };
            poster.post(reply.as_bytes());
        } else if kind == RGFX_CMD_PAGES_BUFFER_ADDRESS {
            let addr = record::<RgfxPagesBufferAddress>(msg)
                .and_then(|m| self.objects.lock().addresses.get(&m.obj_id).copied());
            let reply = RgfxPagesAnswer {
                header: event::<RgfxPagesAnswer>(RGFX_EVT_COMPLETE, h.seqno),
                status: if addr.is_some() {
                    RGFX_STATUS_OK
                } else {
                    RGFX_STATUS_NOT_FOUND
                },
                gpu_address: addr.unwrap_or(0),
                reserved_14: 0,
            };
            poster.post(reply.as_bytes());
        } else {
            let ok = h.size as usize == msg.len()
                && self
                    .objects
                    .lock()
                    .control(&self.region, kind, msg)
                    .is_some();
            eprintln!(
                "reims-d3d12: control={kind:#x} size={} seq={} accepted={ok}",
                msg.len(),
                h.seqno
            );
            // Shared creates/destroys and fence creation are fire-and-forget.
            // A reference to a refused creation fails the command buffer.
            if !ok
                && matches!(
                    kind,
                    RGFX_CMD_LIBRARY_CREATE | RGFX_CMD_LIBRARY_LOOKUP | RGFX_CMD_ARGUMENT_LAYOUT
                )
            {
                poster.post(
                    RgfxComplete {
                        header: event::<RgfxComplete>(RGFX_EVT_COMPLETE, h.seqno),
                        status: RGFX_STATUS_REFUSED,
                        reserved_14: 0,
                    }
                    .as_bytes(),
                );
            }
        }
    }
    fn context_closed(&self, ctx: u32, answer: CompleteAnswer) {
        let mut table = self.objects.lock();
        table.fences.retain(|id, _| context(*id) != ctx);
        table.addresses.retain(|id, _| context(*id) != ctx);
        table.heaps.retain(|id, _| context(*id) != ctx);
        table.buffers.retain(|id, _| context(*id) != ctx);
        drop(table);
        answer.answer(RGFX_STATUS_OK);
    }
    fn block_released(&self, m: &RgfxBlockRelease, answer: CompleteAnswer) {
        let table = self.objects.lock();
        let busy = table
            .buffers
            .values()
            .chain(table.heaps.values())
            .any(|s| s.offset >= m.offset && s.offset - m.offset < m.size);
        drop(table);
        answer.answer(if busy {
            RGFX_STATUS_REFUSED
        } else {
            RGFX_STATUS_OK
        });
    }
    fn device_reset(&self) {
        *self.objects.lock() = Objects::default();
    }
}

// Use MAP_SHARED memfd so gpu-host can pass this exact region to ikernel.
struct Shared {
    fd: i32,
    base: usize,
}
impl Drop for Shared {
    fn drop(&mut self) {
        // SAFETY: only the last owner of the region calls this destructor.
        unsafe {
            libc::munmap(self.base as *mut _, REGION_SIZE as usize);
            libc::close(self.fd);
        }
    }
}
fn shared_region() -> Option<Region> {
    let n = REGION_SIZE as usize;
    // SAFETY: fresh file, sized before mapping. Shared owns both resources.
    unsafe {
        let fd = libc::memfd_create(c"reims-d3d12".as_ptr(), libc::MFD_CLOEXEC);
        if fd < 0 {
            return None;
        }
        if libc::ftruncate(fd, n as _) != 0 {
            libc::close(fd);
            return None;
        }
        let p = libc::mmap(
            ptr::null_mut(),
            n,
            libc::PROT_READ | libc::PROT_WRITE,
            libc::MAP_SHARED | libc::MAP_NORESERVE,
            fd,
            0,
        );
        if p == libc::MAP_FAILED {
            libc::close(fd);
            return None;
        }
        Region::over(
            p.cast(),
            n,
            Box::new(Shared {
                fd,
                base: p as usize,
            }),
        )
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn rings_create(
    gpu: *mut c_void,
    irq: Interrupt,
    owner: *mut c_void,
    name: *const c_char,
) -> *mut Device {
    let Some(region) = shared_region() else {
        return ptr::null_mut();
    };
    let region = Arc::new(region);
    let mut info = RgfxDeviceInfo::new_zeroed();
    info.version = RGFX_DEVICE_INFO_VERSION;
    // SAFETY: native.cpp passes a NUL-terminated UTF-8 device description.
    let name = unsafe { CStr::from_ptr(name) }.to_bytes();
    let n = name.len().min(info.name.len() - 1);
    info.name[..n].copy_from_slice(&name[..n]);
    info.name_len = n as u32;
    info.sizes[RGFX_DEVICE_INFO_MAX_BUFFER_LENGTH] = MAX;
    info.registry_id = 1;
    info.min_linear_alignment_bgra8 = 256;
    info.linear_row_alignment = 256;
    if !region.write(RGFX_DEVICE_INFO_OFFSET, info.as_bytes()) {
        return ptr::null_mut();
    }
    let host = D3D12Platform {
        gpu: gpu as usize,
        irq,
        owner: owner as usize,
        region: region.clone(),
        objects: Mutex::default(),
    };
    let screen = FixedScreen(Mode {
        width: 1280,
        height: 800,
        refresh_mhz: 60000,
        scale_120ths: 0,
    });
    Device::new(region, Box::new(host), Box::new(screen))
        .map_or(ptr::null_mut(), |d| Box::into_raw(Box::new(d)))
}
// The host only calls these with the live pointer returned by rings_create.
#[unsafe(no_mangle)]
extern "C" fn rings_region(d: &Device, n: &mut u64) -> *mut u8 {
    *n = d.region_size();
    d.region_base()
}
#[unsafe(no_mangle)]
extern "C" fn rings_read(d: &Device, offset: u64) -> u32 {
    d.mmio_read(offset)
}
#[unsafe(no_mangle)]
extern "C" fn rings_write(d: &Device, offset: u64, value: u32) {
    d.mmio_write_taking(offset, value)
}
#[unsafe(no_mangle)]
extern "C" fn rings_quiesce(d: &Device) -> bool {
    d.quiesce().is_ok()
}

#[cfg(test)]
mod tests {
    use super::*;
    const QUEUE: u64 = (1 << RGFX_CONTEXT_OBJ_ID_SHIFT) + 1;
    const BUFFER: u64 = QUEUE + 1;
    const FENCE: u64 = QUEUE + 2;
    fn op(tag: u16, body: &[u8]) -> Vec<u8> {
        let h = RgfxOpHeader {
            tag,
            flags: 0,
            len: 8 + body.len() as u32,
        };
        [h.as_bytes(), body].concat()
    }
    fn encoder(body: Vec<u8>) -> Vec<u8> {
        [
            op(RGFX_OP_ENCODER_BEGIN_BLIT, &[]),
            body,
            op(RGFX_OP_ENCODER_END, &[]),
        ]
        .concat()
    }
    fn fill(offset: u64, n: u64) -> Vec<u8> {
        op(
            RGFX_OP_BLIT_FILL_BUFFER,
            RgfxBlitOpFillBuffer {
                buffer_obj_id: BUFFER,
                range_location: offset,
                range_length: n,
                value: 0xb1,
                ..Default::default()
            }
            .as_bytes(),
        )
    }
    #[test]
    fn ranges_are_byte_exact_and_context_scoped() {
        let mut objects = Objects::default();
        objects.buffers.insert(
            BUFFER,
            Span {
                offset: 4096,
                len: 1024,
            },
        );
        let cmd = encoder(fill(3, 1021));
        assert!(matches!(
            objects.decode(QUEUE, &cmd).as_deref(),
            Some([Blit::Fill(
                Span {
                    offset: 4099,
                    len: 1021
                },
                0xb1
            )])
        ));
        assert!(objects.decode(QUEUE * 2, &cmd).is_none());
        for op in [
            fill(3, 1022),
            fill(1, u64::MAX),
            fill(u64::MAX, 2),
            fill(1, 0),
        ] {
            assert!(objects.decode(QUEUE, &encoder(op)).is_none());
        }
    }
    #[test]
    fn reject_partial_malformed_and_render_streams() {
        let mut objects = Objects::default();
        objects.buffers.insert(
            BUFFER,
            Span {
                offset: 4096,
                len: 1024,
            },
        );
        let mut cmd = encoder(fill(0, 1));
        assert!(objects.decode(QUEUE, &cmd[..cmd.len() - 1]).is_none());
        cmd.extend(op(RGFX_OP_ENCODER_BEGIN_RENDER, &[]));
        assert!(objects.decode(QUEUE, &cmd).is_none());
        assert!(objects.decode(QUEUE, &[0; 8]).is_none());
        assert!(objects.decode(QUEUE, &fill(0, 10)).is_none());
    }
    #[test]
    fn require_a_real_fence_update_in_queue_order() {
        let mut objects = Objects::default();
        let wait = op(RGFX_OP_BLIT_WAIT_FOR_FENCE, FENCE.as_bytes());
        let update = op(RGFX_OP_BLIT_UPDATE_FENCE, FENCE.as_bytes());
        assert!(objects.decode(QUEUE, &encoder(update.clone())).is_none());
        objects.fences.insert(FENCE, None);
        assert!(objects.decode(QUEUE, &encoder(wait.clone())).is_none());
        let both = [encoder(update), encoder(wait.clone())].concat();
        assert!(objects.decode(QUEUE, &both).is_some());
        objects.fences.insert(FENCE, Some(QUEUE));
        assert!(objects.decode(QUEUE, &encoder(wait.clone())).is_some());
        assert!(objects.decode(QUEUE + 10, &encoder(wait)).is_none());
    }
    #[test]
    fn refuse_copyback_after_revocation() {
        let r = Region::new(8192).unwrap();
        r.grant(1, 4096, 4096);
        assert!(r.write_held(1, 4096, &[0x7e]));
        assert!(!r.write_held(2, 4096, &[0x99]));
        assert!(!r.write_held(1, 8191, &[1, 2]));
        r.revoke(4096);
        assert!(!r.write_held(1, 4096, &[0x44]));
        assert_eq!(r.read(4096, 1), Some(vec![0x7e]));
    }
}
