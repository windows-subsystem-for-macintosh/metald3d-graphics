// SPDX-License-Identifier: GPL-3.0-or-later
// The bridge lives at a real execution point, not in the screen sender. Only
// private, fenced copies cross to D3D12. Mesa object IDs and addresses stay here.
#include "md_bridge.h"
#include "vk_render_pass.h"
#include "md_profile.inc"
#include "lp_texture.h"
#include "lp_texture_handle.h"
#include <dlfcn.h>
#include <unistd.h>

struct md_source {
    struct rendering_state* s;
    const struct pipe_draw_start_count_bias* draw;
    uintptr_t lo, hi;
};
static _Thread_local md_step_t md_step;
static _Thread_local void* md_lib;
static _Thread_local unsigned md_rev, md_in_pass, md_query_count;
static _Thread_local bool md_compare, md_live, md_multi, md_simple;
static _Thread_local unsigned md_has_draws;
static _Thread_local unsigned md_diag;

// The control is a number in a read-only bind owned by WSM, not a path supplied
// by the guest. Switch at a queue boundary only, with no live GPU work.
static void md_begin_buffer(void) {
    md_live = md_multi = md_simple = false;
    md_has_draws=0;
    md_query_count = 0;
    md_in_pass = 0;
    if (!getenv("METALD3D_ENABLE"))
        return;
    FILE* fp = fopen("/opt/wsm/md/revision", "re");
    if (!fp)
        return;
    unsigned revision = 0;
    int n = fscanf(fp, "%u", &revision);
    fclose(fp);
    if (n != 1 || revision == 0 || revision > 9999)
        return;
    if (md_rev != revision) {
        if (md_step)
            md_step(MD_DESTROY, NULL);
        md_step = NULL;
        if (md_lib)
            dlclose(md_lib);
        char path[120];
        snprintf(path, sizeof path, "/opt/wsm/md/r%u/libmetald3d.so", revision);
        md_lib = dlopen(path, RTLD_NOW | RTLD_LOCAL);
        if (md_lib)
            md_step = (md_step_t)dlsym(md_lib, "metald3d_step");
        fprintf(stderr, "md3d revision=%u loaded=%d\n", revision, md_step != NULL);
        md_rev = revision;
        md_diag=0;
    }
    if (!md_step)
        return;
    struct md_input in = {.abi = MD_ABI, .size = sizeof in, .revision = md_rev};
    int rc=md_step(MD_BEGIN,&in);
    md_multi=rc==MD_SEGMENTED;
    md_live=md_multi || rc==MD_TAKEN;
}

static void md_event(enum md_event event) {
    if (md_live && md_step(event, NULL) == MD_ABORT) {
        fprintf(stderr, "md3d error=ambiguous_submission\n");
        abort(); // never re-submit or retire a guest fence after an uncertain GPU failure
    }
}
// Conservatively stop aggregation on a CPU-accessible alias. A range
// is a residency check only; the plugin never dereferences this operand.
static bool md_hazard(enum md_event op,const void *p,uint64_t bytes) {
    if(!md_multi)return false;
    if(!p || !bytes || bytes>UINT32_MAX)return true;
    struct md_input in={.abi=MD_ABI,.size=sizeof in,.target=(uint8_t*)p,.width=(unsigned)bytes};
    return md_step(op,&in)!=0;
}
static void md_sync(void* context) {
    struct md_source* src = context;
    finish_fence(src->s);
}
static int md_read(void* context, uint64_t addr, void* out, uint32_t size) {
    struct md_source* src = context;
    struct lvp_device* dev = src->s->device;
    if (!addr || size == 0 || size > 64 || addr > UINTPTR_MAX - size)
        return 0;
    if(md_hazard(MD_READ_GUARD,(const void*)(uintptr_t)addr,size))return 0;
    // The draw owns the referenced buffers until completion. Validate every range
    // against the active device's BDA registrations, not the process address space.
    if (addr >= src->lo && addr + size <= src->hi) {
        memcpy(out, (const void*)(uintptr_t)addr, size);
        return 1;
    }
    int valid = 0;
    simple_mtx_lock(&dev->bda_lock);
    hash_table_foreach(&dev->bda, he) {
        const struct lvp_buffer* buf = he->data;
        uintptr_t base = (uintptr_t)he->key;
        if (!base || !buf || !buf->map || (uintptr_t)buf->map != base ||
            buf->vk.size > UINTPTR_MAX - base || addr < base || addr + size > base + buf->vk.size ||
            !buf->bo || (buf->bo->flags & PIPE_RESOURCE_FLAG_SPARSE))
            continue;
        src->lo = base;
        src->hi = base + buf->vk.size;
        memcpy(out, (const void*)(uintptr_t)addr, size);
        valid = 1;
        break;
    }
    simple_mtx_unlock(&dev->bda_lock);
    return valid;
}
static unsigned md_format(enum pipe_format fmt) {
    // DXGI format IDs are part of the bridge contract.
    switch (fmt) {
    case PIPE_FORMAT_B8G8R8A8_UNORM:
        return 87;
    case PIPE_FORMAT_B8G8R8X8_UNORM:
        return 88;
    case PIPE_FORMAT_B8G8R8A8_SRGB:
        return 91;
    case PIPE_FORMAT_R8G8B8A8_UNORM:
        return 28;
    case PIPE_FORMAT_R8G8B8A8_SRGB:
        return 29;
    case PIPE_FORMAT_R8_UNORM:
        return 61;
    case PIPE_FORMAT_A8_UNORM:
        return 65;
    case PIPE_FORMAT_L8A8_UNORM:
        return 10001;
    case PIPE_FORMAT_R8G8_UNORM:
        return 49;
    case PIPE_FORMAT_R16G16B16A16_FLOAT:
        return 10;
    case PIPE_FORMAT_R32_FLOAT:
        return 41;
    case PIPE_FORMAT_R16_FLOAT:
        return 54;
    default:
        return 0;
    }
}

static const struct lp_descriptor* md_desc(struct rendering_state* s, uint64_t token, int type) {
    unsigned set_number = (unsigned)(token >> 32);
    uint32_t off = (uint32_t)token;
    if (!set_number || set_number > MAX_SETS || off % sizeof(struct lp_descriptor))
        return NULL;
    struct lvp_descriptor_set* set = s->desc_sets[LVP_PIPELINE_GRAPHICS][set_number - 1];
    if (!set || !set->map || !set->layout ||
        s->const_buffer[MESA_SHADER_FRAGMENT][set_number - 1].buffer != set->bo)
        return NULL;
    unsigned j = off / sizeof(struct lp_descriptor);
    if (j >= set->layout->size)
        return NULL;
    for (unsigned i = 0; i < set->layout->binding_count; i++) {
        struct lvp_descriptor_set_binding_layout* b = &set->layout->binding[i];
        if (!b->valid || b->type != (VkDescriptorType)type || b->stride != 1 || j < b->descriptor_index ||
            j - b->descriptor_index >= b->array_size)
            continue;
        return (const struct lp_descriptor*)set->map + j;
    }
    return NULL;
}

static int md_texture(void* context, uint64_t token, uint64_t sampler, int input, struct md_image* out) {
    struct rendering_state* s = ((struct md_source*)context)->s;
    const struct lp_descriptor* d =
        md_desc(s, token, input ? VK_DESCRIPTOR_TYPE_INPUT_ATTACHMENT : VK_DESCRIPTOR_TYPE_SAMPLED_IMAGE);
    if (!d)
        return 1;
    if (input) {
        if (!d->image.base)
            return 2;
        out->base = (const uint8_t*)d->image.base + d->image.base_offset;
        out->width = d->image.width;
        out->height = d->image.height;
        out->pitch = d->image.row_stride;
        return 0;
    }
    const struct lp_texture_functions* f = d->functions;
    if (!f || !d->texture.base || !f->sampled)
        return 3;
    const struct lp_static_texture_state* a = &f->state.static_state;
    const struct lp_jit_texture* t = &f->state.dynamic_state;
    if (a->target != PIPE_TEXTURE_2D || a->tiled || !t->width || !t->height || t->last_level >= 16 ||
        t->last_level < t->first_level || t->depth > 1)
        return 4;
    out->format = md_format(a->format);
    if (!out->format)
        return 1000 + (int)a->format;
    out->swizzle = a->swizzle_r | (a->swizzle_g << 3) | (a->swizzle_b << 6) | (a->swizzle_a << 9);
    out->base = d->texture.base;
    out->width = u_minify(t->width, t->first_level);
    out->height = u_minify(t->height, t->first_level);
    out->pitch = t->row_stride[t->first_level];
    out->mip_count = 1 + t->last_level - t->first_level;
    for (unsigned j = 0; j < out->mip_count; j++) {
        out->offset[j] = t->mip_offsets[t->first_level + j];
        out->stride[j] = t->row_stride[t->first_level + j];
    }
    if (sampler == UINT64_MAX) {
        out->wrap_s = out->wrap_t = 2;
        out->mip_filter = 2;
        return 0;
    }
    const struct lp_descriptor* sd = md_desc(s, sampler, VK_DESCRIPTOR_TYPE_SAMPLER);
    if (!sd)
        return 5;
    struct lp_sampler_matrix* m = f->matrix;
    if (!m)
        return 6;
    unsigned idx = sd->texture.sampler_index;
    simple_mtx_lock(&m->lock);
    if (idx >= m->sampler_count) {
        simple_mtx_unlock(&m->lock);
        return 7;
    }
    struct lp_static_sampler_state sam = m->samplers[idx];
    simple_mtx_unlock(&m->lock);
    if (!sam.normalized_coords)
        return 8;
    if (sam.compare_mode || sam.reduction_mode || sam.aniso > 16)
        return 9;
    out->anisotropy = sam.aniso;
    memcpy(out->border, &sd->sampler.border_color, sizeof out->border);
    out->wrap_s = sam.wrap_s;
    out->wrap_t = sam.wrap_t;
    out->min_filter = sam.min_img_filter;
    out->mag_filter = sam.mag_img_filter;
    out->mip_filter = sam.min_mip_filter;
    out->min_lod = sd->sampler.min_lod;
    out->max_lod = sd->sampler.max_lod;
    out->lod_bias = sd->sampler.lod_bias;
    return 0;
}

static int md_vertices(void* context, float* dst, uint32_t n, uint32_t count) {
    struct md_source* src = context;
    struct rendering_state* s = src->s;
    const struct pipe_draw_start_count_bias* draw = src->draw;
    if (count != draw->count || n > 4 || n > s->velem.count || count > 8192)
        return 1;
    const uint8_t* ix = NULL;
    unsigned size = s->info.index_size;
    if (size) {
        struct pipe_resource* ib = s->info.index.resource;
        if ((size != 2 && size != 4) || s->info.has_user_indices || !ib || ib->target != PIPE_BUFFER ||
            ib->flags & PIPE_RESOURCE_FLAG_SPARSE || ((uint64_t)draw->start + count) * size > ib->width0)
            return 2;
        ix = llvmpipe_resource(ib)->data;
        if (!ix || md_hazard(MD_READ_GUARD,ix+draw->start*size,(uint64_t)count*size))
            return 3;
    }
    for (unsigned a = 0; a < n; a++) {
        struct pipe_vertex_element* e = &s->velem.velems[a];
        unsigned idx = e->vertex_buffer_index;
        if (idx >= s->num_vb || idx >= PIPE_MAX_ATTRIBS || e->instance_divisor || e->dual_slot)
            return 4;
        struct pipe_vertex_buffer* vb = &s->vb[idx];
        struct pipe_resource* vbres = vb->buffer.resource;
        if (vb->is_user_buffer || !vbres || vbres->target != PIPE_BUFFER ||
            (vbres->flags & PIPE_RESOURCE_FLAG_SPARSE))
            return 5;
        const uint8_t* mem = llvmpipe_resource(vbres)->data;
        enum pipe_format fmt = e->src_format;
        unsigned nb = util_format_get_blocksize(fmt);
        if (md_hazard(MD_READ_GUARD,mem,vbres->width0))return 9;
        if (!mem || !nb || nb > 16 || util_format_is_pure_integer(fmt) ||
            !util_format_unpack_description(fmt)->unpack_rgba)
            return 6;
        for (unsigned j = 0; j < count; j++) {
            uint64_t index = (uint64_t)draw->start + j;
            if (ix) {
                uint32_t raw = 0;
                memcpy(&raw, ix + index * size, size);
                int64_t value = (int64_t)raw + draw->index_bias;
                if (value < 0 || value > UINT32_MAX)
                    return 7;
                index = value;
            }
            uint64_t offset = (uint64_t)vb->buffer_offset + e->src_offset + index * e->src_stride;
            if (offset + nb > vbres->width0)
                return 8;
            float* v = dst + j * 16 + a * 4;
            util_format_unpack_rgba(fmt, v, mem + offset, 1);
        }
    }
    return 0;
}
static int md_setup(struct rendering_state* s, struct md_input* i) {
    const struct pipe_surface* p = &s->framebuffer.cbufs[0];
    if ((s->fb_remapped && s->fb_map[0]!=0) || s->color_att_count != 1 || s->framebuffer.nr_cbufs != 1 || !p->texture || s->ds_imgv ||
        s->color_att[0].resolve_imgv || s->color_att[0].read_only || s->forced_sample_count ||
        s->framebuffer.layers != 1 || s->framebuffer.viewmask || s->rast_samples != 1 ||
        p->texture->nr_samples > 1)
        return 1;
    if (p->texture->target != PIPE_TEXTURE_2D || p->texture->flags & PIPE_RESOURCE_FLAG_SPARSE ||
        p->first_layer || p->last_layer || p->level >= LP_MAX_TEXTURE_LEVELS ||
        p->level > p->texture->last_level)
        return 2;
    struct llvmpipe_resource* r = llvmpipe_resource(p->texture);
    if (!r->tex_data || r->dt)
        return 3;
    i->target = (uint8_t*)r->tex_data + r->mip_offsets[p->level];
    i->width = u_minify(p->texture->width0, p->level);
    i->height = u_minify(p->texture->height0, p->level);
    i->pitch = r->row_stride[p->level];
    i->format = md_format(p->format);
    if (!i->format)
        return 1000 + (int)p->format;
    if (i->width > 8192 || i->height > 8192 ||
        i->pitch < (uint64_t)i->width * util_format_get_blocksize(p->format) || i->pitch > (1u << 22))
        return 4;
    if (s->shaders[MESA_SHADER_GEOMETRY] || s->shaders[MESA_SHADER_TESS_CTRL] ||
        s->shaders[MESA_SHADER_TESS_EVAL] || !s->shaders[MESA_SHADER_VERTEX] ||
        !s->shaders[MESA_SHADER_FRAGMENT] || s->num_so_targets || s->conditional_rendering.enabled ||
        s->info.instance_count != 1 || s->info.start_instance || i->count == 0 || i->count > 8192 ||
        (s->info.primitive_restart && s->info.index_size) ||
        (s->info.mode != MESA_PRIM_TRIANGLES && s->info.mode != MESA_PRIM_TRIANGLE_STRIP))
        return 5;
    if (s->num_viewports != 1 || s->num_scissors != 1 || s->rs_state.rasterizer_discard ||
        s->rs_state.fill_front != PIPE_POLYGON_MODE_FILL ||
        s->rs_state.fill_back != PIPE_POLYGON_MODE_FILL || s->blend_state.logicop_enable ||
        s->color_write_disables & 1 || s->blend_state.alpha_to_coverage || !(s->sample_mask & 1) ||
        md_query_count || s->framebuffer.zsbuf.texture)
        return 6;
    const struct pipe_rt_blend_state* b = &s->blend_state.rt[0];
    i->blend =
        (struct md_blend){b->blend_enable,     b->rgb_src_factor,   b->rgb_dst_factor, b->rgb_func,
                          b->alpha_src_factor, b->alpha_dst_factor, b->alpha_func,     b->colormask};
    i->cull = s->rs_state.cull_face;
    i->ccw = s->rs_state.front_ccw;
    memcpy(i->scale, s->viewports[0].scale, sizeof i->scale);
    memcpy(i->translate, s->viewports[0].translate, sizeof i->translate);
    i->primitive = s->info.mode;
    i->attributes = s->velem.count;
    i->indexed = s->info.index_size;
    i->push = s->push_constants;
    i->push_size = s->push_size[LVP_PIPELINE_GRAPHICS];
    i->area[0] = s->render_area.offset.x;
    i->area[1] = s->render_area.offset.y;
    i->area[2] = s->render_area.extent.width;
    i->area[3] = s->render_area.extent.height;
    i->left = MAX2(s->scissors[0].minx, i->area[0]);
    i->top = MAX2(s->scissors[0].miny, i->area[1]);
    i->right = MIN2(s->scissors[0].maxx, i->area[0] + i->area[2]);
    i->bottom = MIN2(s->scissors[0].maxy, i->area[1] + i->area[3]);
    if (i->left >= i->right || i->top >= i->bottom || i->right > i->width || i->bottom > i->height)
        return 7;
    i->load_op = s->color_att[0].load_op;
    i->store_op = s->color_att[0].store_op;
    memcpy(i->clear_value, &s->color_att[0].clear_value.color, sizeof i->clear_value);
    return 0;
}

// Conservatively drain the direct queue before operations that may have side
// effects. State setters that do not touch resources may stay in a draw run.
static bool md_simple_pass(struct rendering_state *s,const VkRenderingInfo *r) {
    if(!r || (r->flags & ~VK_RENDERING_INPUT_ATTACHMENT_NO_CONCURRENT_WRITES_BIT_MESA) || r->pNext || s->poison_mem || s->conditional_rendering.enabled ||
        r->colorAttachmentCount!=1 || !r->pColorAttachments || r->layerCount!=1 || r->viewMask ||
        (r->pDepthAttachment && r->pDepthAttachment->imageView) ||
        (r->pStencilAttachment && r->pStencilAttachment->imageView))return false;
    const VkRenderingAttachmentInfo *a=r->pColorAttachments;
    if(a->pNext) {
        const VkBaseInStructure *ext=a->pNext;
        if(a->loadOp!=VK_ATTACHMENT_LOAD_OP_CLEAR || ext->pNext ||
           ext->sType!=VK_STRUCTURE_TYPE_RENDERING_ATTACHMENT_INITIAL_LAYOUT_INFO_MESA)return false;
    }
    if(!a->imageView || a->resolveMode!=VK_RESOLVE_MODE_NONE || a->resolveImageView)return false;
    const struct lvp_image_view *v=lvp_image_view_from_handle(a->imageView);
    if(!v || !v->image || v->plane_count!=1 || v->image->plane_count!=1 || v->vk.base_array_layer!=0)return false;
    struct pipe_resource *p=v->image->planes[0].bo;
    if(!p || p->nr_samples>1 || p->target!=PIPE_TEXTURE_2D || p->flags&PIPE_RESOURCE_FLAG_SPARSE)return false;
    if(a->loadOp==VK_ATTACHMENT_LOAD_OP_CLEAR) {
        const unsigned level=v->vk.base_mip_level;
        struct llvmpipe_resource *res=llvmpipe_resource(p);
        if(level>=LP_MAX_TEXTURE_LEVELS || level>p->last_level || res->dt || !res->tex_data)return false;
        const uint8_t *addr=(const uint8_t*)res->tex_data+res->mip_offsets[level];
        if(md_hazard(MD_CLEAR_GUARD,addr,(uint64_t)res->row_stride[level]*u_minify(p->height0,level)))return false;
    }
    return true;
}
static bool md_internal_dependency(const VkDependencyInfo *d) {
    // No coalescing past ownership transfers, visibility to a host,
    // or an external synchronization point. Internal load/use remains
    // ordered by resource barriers and queue order in the D3D list.
    if(!d || d->pNext || d->bufferMemoryBarrierCount)return false;
    for(unsigned i=0;i<d->memoryBarrierCount;i++){
        const VkMemoryBarrier2 *b=d->pMemoryBarriers+i;
        if(b->pNext || ((b->srcStageMask|b->dstStageMask)&VK_PIPELINE_STAGE_2_HOST_BIT) ||
           ((b->srcAccessMask|b->dstAccessMask)&(VK_ACCESS_2_HOST_READ_BIT|VK_ACCESS_2_HOST_WRITE_BIT)))return false;
    }
    for(unsigned i=0;i<d->imageMemoryBarrierCount;i++){
        const VkImageMemoryBarrier2 *b=d->pImageMemoryBarriers+i;
        if(b->pNext || b->srcQueueFamilyIndex!=b->dstQueueFamilyIndex ||
           ((b->srcStageMask|b->dstStageMask)&VK_PIPELINE_STAGE_2_HOST_BIT) ||
           ((b->srcAccessMask|b->dstAccessMask)&(VK_ACCESS_2_HOST_READ_BIT|VK_ACCESS_2_HOST_WRITE_BIT)))return false;
    }
    return true;
}
static void md_before(struct rendering_state *s,const struct vk_cmd_queue_entry *cmd) {
    const unsigned type=cmd->type;
    if (!md_live)
        return;
    if(md_multi && md_has_draws && md_diag<120 && getenv("METALD3D_PROFILE")) {
        const char *name=type<VK_CMD_TYPE_COUNT?vk_cmd_queue_type_names[type]:"custom";
        if(type==VK_CMD_BEGIN_RENDERING){
            const VkRenderingInfo *info=cmd->u.begin_rendering.rendering_info;
            const VkBaseInStructure *next=info->pNext;
            fprintf(stderr,"md3d path rev=%u step=%u %s ok=%d count=%u flags=%u chain=%d\n",md_rev,md_diag++,name,
                md_simple_pass(s,info),info->colorAttachmentCount,info->flags,next?(int)next->sType:0);
        }else if(type==VK_CMD_PIPELINE_BARRIER2) {
            const VkDependencyInfo *b=cmd->u.pipeline_barrier2.dependency_info;
            fprintf(stderr,"md3d path rev=%u step=%u %s ok=%d buffers=%u images=%u\n",md_rev,md_diag++,name,md_internal_dependency(b),b->bufferMemoryBarrierCount,b->imageMemoryBarrierCount);
        }else if(strncmp(name,"VK_CMD_SET_",11) && strncmp(name,"VK_CMD_BIND_",12) && strncmp(name,"VK_CMD_PUSH_",12)){
            fprintf(stderr,"md3d path rev=%u step=%u %s simple=%d\n",md_rev,md_diag++,name,md_simple);
        }
    }
    if(md_multi && !md_query_count){
        if(type==VK_CMD_BEGIN_RENDERING){
            md_simple=md_simple_pass(s,cmd->u.begin_rendering.rendering_info);
            if(!md_simple)md_event(MD_FLUSH);
            md_in_pass=1;return;
        }
        if(type==VK_CMD_END_RENDERING && md_simple){md_in_pass=0;md_simple=false;return;}
        if(type==VK_CMD_PIPELINE_BARRIER2 && md_internal_dependency(cmd->u.pipeline_barrier2.dependency_info))return;
    }
    switch ((unsigned)type) {
    case VK_CMD_DRAW:
    case VK_CMD_DRAW_INDEXED:
    case VK_CMD_BIND_PIPELINE:
    case VK_CMD_SET_SCISSOR:
    case VK_CMD_SET_SCISSOR_WITH_COUNT:
    case VK_CMD_SET_RENDERING_INPUT_ATTACHMENT_INDICES:
    case VK_CMD_SET_RENDERING_ATTACHMENT_LOCATIONS:
    case VK_CMD_SET_VIEWPORT:
    case VK_CMD_SET_VIEWPORT_WITH_COUNT:
    case VK_CMD_BIND_DESCRIPTOR_SETS2:
    case VK_CMD_PUSH_CONSTANTS2:
    case VK_CMD_BIND_VERTEX_BUFFERS2:
    case VK_CMD_BIND_INDEX_BUFFER:
    case VK_CMD_BIND_INDEX_BUFFER2:
    case VK_CMD_SET_BLEND_CONSTANTS:
    case VK_CMD_SET_CULL_MODE:
    case VK_CMD_SET_FRONT_FACE:
    case VK_CMD_SET_PRIMITIVE_TOPOLOGY:
    case VK_CMD_SET_LINE_WIDTH:
    case VK_CMD_SET_STENCIL_REFERENCE:
    case VK_CMD_SET_DEPTH_BIAS:
        return;
    case VK_CMD_SET_DEPTH_BOUNDS:
    case VK_CMD_SET_STENCIL_COMPARE_MASK:
    case VK_CMD_SET_STENCIL_WRITE_MASK:
    case VK_CMD_SET_DEPTH_TEST_ENABLE:
    case VK_CMD_SET_DEPTH_WRITE_ENABLE:
    case VK_CMD_SET_DEPTH_COMPARE_OP:
    case VK_CMD_SET_DEPTH_BOUNDS_TEST_ENABLE:
    case VK_CMD_SET_STENCIL_TEST_ENABLE:
    case VK_CMD_SET_STENCIL_OP:
    case VK_CMD_SET_LINE_STIPPLE:
    case VK_CMD_SET_DEPTH_BIAS_ENABLE:
    case VK_CMD_SET_LOGIC_OP_EXT:
    case VK_CMD_SET_PATCH_CONTROL_POINTS_EXT:
    case VK_CMD_SET_PRIMITIVE_RESTART_ENABLE:
    case VK_CMD_SET_RASTERIZER_DISCARD_ENABLE:
    case VK_CMD_SET_COLOR_WRITE_ENABLE_EXT:
    case VK_CMD_SET_POLYGON_MODE_EXT:
    case VK_CMD_SET_TESSELLATION_DOMAIN_ORIGIN_EXT:
    case VK_CMD_SET_DEPTH_CLAMP_ENABLE_EXT:
    case VK_CMD_SET_DEPTH_CLIP_ENABLE_EXT:
    case VK_CMD_SET_LOGIC_OP_ENABLE_EXT:
    case VK_CMD_SET_SAMPLE_MASK_EXT:
    case VK_CMD_SET_RASTERIZATION_SAMPLES_EXT:
    case VK_CMD_SET_ALPHA_TO_COVERAGE_ENABLE_EXT:
    case VK_CMD_SET_ALPHA_TO_ONE_ENABLE_EXT:
    case VK_CMD_SET_DEPTH_CLIP_NEGATIVE_ONE_TO_ONE_EXT:
    case VK_CMD_SET_LINE_RASTERIZATION_MODE_EXT:
    case VK_CMD_SET_LINE_STIPPLE_ENABLE_EXT:
    case VK_CMD_SET_PROVOKING_VERTEX_MODE_EXT:
    case VK_CMD_SET_COLOR_WRITE_MASK_EXT:
    case VK_CMD_SET_ATTACHMENT_FEEDBACK_LOOP_ENABLE_EXT:
    case VK_CMD_SET_VERTEX_INPUT_EXT:
    case VK_CMD_SET_COLOR_BLEND_ENABLE_EXT:
    case VK_CMD_SET_COLOR_BLEND_EQUATION_EXT:
        return;
    default:
        md_event(MD_FLUSH);
        if(md_in_pass)md_in_pass=2;
    }
    if (type == VK_CMD_BEGIN_QUERY || type == VK_CMD_BEGIN_QUERY_INDEXED_EXT)
        md_query_count++;
    if ((type == VK_CMD_END_QUERY || type == VK_CMD_END_QUERY_INDEXED_EXT) && md_query_count)
        md_query_count--;
    if (type == VK_CMD_BEGIN_RENDERING)
        md_in_pass = 1;
    else if (type == VK_CMD_END_RENDERING)
        md_in_pass = 0;
}
static bool md_draw(struct rendering_state* s, const struct pipe_draw_start_count_bias* draw) {
    if (!md_live) {
        md_profile(s, draw);
        return false;
    }
    struct md_source src = {s, draw, 0, 0};
    struct md_input i = {.abi = MD_ABI,
                         .size = sizeof i,
                         .context = &src,
                         .sync = md_sync,
                         .read = md_read,
                         .vertices = md_vertices,
                         .texture = md_texture,
                         .vs = md_key(s->shaders[MESA_SHADER_VERTEX]),
                         .ps = md_key(s->shaders[MESA_SHADER_FRAGMENT]),
                         .count = draw->count,
                         .first = draw->start,
                         .attachment_first = md_in_pass == 1,
                         .query = md_query_count,
                         .revision = md_rev};
    i.reject = md_in_pass ? md_setup(s, &i) : 8;
    if (md_in_pass)
        md_in_pass = 2;
    md_has_draws++;
    int rc = md_step(MD_DRAW, &i);
    if (rc == MD_ABORT)
        abort();
    md_compare = (rc == MD_COMPARE);
    return rc == MD_TAKEN;
}
static void md_after(struct rendering_state* s) {
    if (md_live && md_compare) {
        finish_fence(s);
        md_event(MD_AFTER);
        md_compare = false;
    }
}
