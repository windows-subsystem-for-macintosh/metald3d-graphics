// SPDX-License-Identifier: GPL-3.0-or-later
//
// An independent probe of the GPU link (kernel/gpu_link.h), for a WSM Linux host: it
// connects to a gpu-host's socket, sends kHello and validates the device record the way
// ikernel's adopt() (kernel/gpu.cpp) validates it, then kOpen and validates the client's
// number, its key and the region's file, maps the region and reads it, then closes and
// does it all again on a fresh connection, which is the host's cleanup under test.
// Nothing of ikernel's is included; gpu_link.h is plain C++ the host builds too.
//
//   gpu-link-probe SOCKET
//
// The region is read, not written: what the device does with its blocks is the library's
// and the harness's to verify (reims-vgpu's C API test host). Exits 0 and prints
// PROBE_PASS when every step holds; 1 otherwise, naming the first.

#include "../../kernel/gpu_link.h"

#include <errno.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <unistd.h>

#include <cstdint>
#include <vector>

using namespace idroid;

namespace {

// kernel/gpu.cpp's Record: the kHello reply's bytes, 48 of them, then the device info
// and the video caps.
struct Record {
  uint32_t magic;  // "IGDV"
  uint32_t wire_version;
  uint64_t region_size;
  uint64_t features;
  uint64_t taken;
  uint32_t features_ext;
  uint32_t device_info_size;
  uint32_t video_caps_size;
  uint32_t reserved;
};
static_assert(sizeof(Record) == 48, "the record is 48 bytes");
constexpr uint32_t kRecordMagic = 0x56444749;
constexpr uint32_t kWireVersion = 3;  // kernel/gpu.cpp's kRgfxWireVersion

int dial(const char* path) {
  int fd = socket(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC, 0);
  if (fd < 0) return -1;
  sockaddr_un addr{};
  addr.sun_family = AF_UNIX;
  const size_t len = strlen(path);
  memcpy(addr.sun_path, path, len);
  if (path[0] == '@') addr.sun_path[0] = 0;
  if (connect(fd, reinterpret_cast<sockaddr*>(&addr),
              static_cast<socklen_t>(offsetof(sockaddr_un, sun_path) + len)) != 0) {
    const int error = errno;
    close(fd);
    errno = error;
    return -1;
  }
  return fd;
}

// One request and its reply, as kernel/gpu.cpp's exchange() does: the request whole in
// one message, the reply into a buffer of its header and kStructMax, any file it carries
// in *passed.
bool exchange(int fd, const gpulink::Request& rq, gpulink::Reply& rp, std::vector<uint8_t>& bytes,
              int* passed) {
  iovec out = {const_cast<gpulink::Request*>(&rq), sizeof rq};
  msghdr msg{};
  msg.msg_iov = &out;
  msg.msg_iovlen = 1;
  ssize_t n;
  do n = sendmsg(fd, &msg, MSG_NOSIGNAL); while (n < 0 && errno == EINTR);
  if (n != static_cast<ssize_t>(sizeof rq)) return false;
  std::vector<uint8_t> buf(sizeof rp + gpulink::kStructMax);
  iovec in{buf.data(), buf.size()};
  alignas(cmsghdr) char control[CMSG_SPACE(sizeof(int))];
  msghdr reply{};
  reply.msg_iov = &in;
  reply.msg_iovlen = 1;
  reply.msg_control = control;
  reply.msg_controllen = sizeof control;
  do n = recvmsg(fd, &reply, MSG_CMSG_CLOEXEC); while (n < 0 && errno == EINTR);
  if (n < 0) return false;
  int got = -1;
  for (cmsghdr* cm = CMSG_FIRSTHDR(&reply); cm; cm = CMSG_NXTHDR(&reply, cm)) {
    if (cm->cmsg_level != SOL_SOCKET || cm->cmsg_type != SCM_RIGHTS) continue;
    if (cm->cmsg_len < CMSG_LEN(0)) continue;
    const size_t count = (cm->cmsg_len - CMSG_LEN(0)) / sizeof(int);
    for (size_t i = 0; i < count; ++i) {
      int fd_in = -1;
      memcpy(&fd_in, CMSG_DATA(cm) + i * sizeof(int), sizeof fd_in);
      if (got < 0) got = fd_in;
      else if (fd_in >= 0) close(fd_in);
    }
  }
  if (n < static_cast<ssize_t>(sizeof rp)) return false;
  if (reply.msg_flags & (MSG_TRUNC | MSG_CTRUNC)) return false;
  memcpy(&rp, buf.data(), sizeof rp);
  if (sizeof rp + rp.struct_out_size != static_cast<size_t>(n)) return false;
  if (rp.scalars_out > gpulink::kScalars) return false;
  bytes.assign(buf.begin() + sizeof rp, buf.begin() + n);
  if (passed) *passed = got;
  return true;
}

int fail(const char* what, int64_t value) {
  fprintf(stderr, "PROBE_FAIL %s (errno %d: %s, value %lld)\n", what, errno, strerror(errno),
          static_cast<long long>(value));
  return 1;
}

}  // namespace

int main(int argc, char** argv) {
  if (argc != 2) {
    fprintf(stderr, "usage: %s SOCKET\n", argv[0]);
    return 2;
  }
  const char* path = argv[1];
  for (int round = 1; round <= 2; round++) {
    printf("--- round %d ---\n", round);
    const int fd = dial(path);
    if (fd < 0) return fail("connect", errno);
    // kHello, as ikernel's use_host() sends it: the magic and the op, nothing else.
    gpulink::Request rq{};
    rq.magic = gpulink::kMagic;
    rq.op = gpulink::kHello;
    gpulink::Reply rp{};
    std::vector<uint8_t> bytes;
    if (!exchange(fd, rq, rp, bytes, nullptr)) return fail("kHello exchange", errno);
    if (rp.result != 0) return fail("kHello result", rp.result);
    Record r{};
    if (bytes.size() < sizeof r) return fail("kHello: short record", static_cast<int64_t>(bytes.size()));
    memcpy(&r, bytes.data(), sizeof r);
    if (r.magic != kRecordMagic) return fail("kHello: record magic", r.magic);
    if (r.wire_version != kWireVersion) return fail("kHello: wire version", r.wire_version);
    if (r.region_size < (4ull << 20) || r.region_size > (4ull << 30) ||
        (r.region_size & (r.region_size - 1)) != 0)
      return fail("kHello: region size", static_cast<int64_t>(r.region_size));
    if (r.device_info_size == 0 || r.device_info_size > (1u << 20))
      return fail("kHello: device info size", r.device_info_size);
    if (r.video_caps_size > (1u << 20)) return fail("kHello: video caps size", r.video_caps_size);
    if (bytes.size() != sizeof r + r.device_info_size + r.video_caps_size)
      return fail("kHello: record size", static_cast<int64_t>(bytes.size()));
    printf("hello: wire %u, region %llu MiB, features 0x%llx ext 0x%x, taken 0x%llx, "
           "device_info %u bytes, video_caps %u bytes\n",
           r.wire_version, static_cast<unsigned long long>(r.region_size >> 20),
           static_cast<unsigned long long>(r.features), r.features_ext,
           static_cast<unsigned long long>(r.taken), r.device_info_size, r.video_caps_size);
    // kOpen: the client's number and key, and the region's file.
    gpulink::Request orq{};
    orq.magic = gpulink::kMagic;
    orq.op = gpulink::kOpen;
    gpulink::Reply orp{};
    int region = -1;
    std::vector<uint8_t> obytes;
    if (!exchange(fd, orq, orp, obytes, &region)) return fail("kOpen exchange", errno);
    if (orp.result != 0) return fail("kOpen result", orp.result);
    if (!orp.client) return fail("kOpen: no client number", 0);
    if (region < 0) return fail("kOpen: no region file", 0);
    struct stat st{};
    if (fstat(region, &st) != 0) return fail("kOpen: fstat", errno);
    if (!S_ISREG(st.st_mode)) return fail("kOpen: region is not a regular file", 0);
    if (static_cast<uint64_t>(st.st_size) < r.region_size)
      return fail("kOpen: region file too small", static_cast<int64_t>(st.st_size));
    printf("open: client %llu, key 0x%llx, map_offset %llu, map_size %llu, region fd %d "
           "(%lld bytes)\n",
           static_cast<unsigned long long>(orp.client), static_cast<unsigned long long>(orp.key),
           static_cast<unsigned long long>(orp.map_offset),
           static_cast<unsigned long long>(orp.map_size), region,
           static_cast<long long>(st.st_size));
    // The region, mapped and read: its bytes are the device's registers and blocks.
    const size_t map_len = static_cast<size_t>(r.region_size);
    void* at = mmap(nullptr, map_len, PROT_READ, MAP_SHARED, region, 0);
    if (at == MAP_FAILED) return fail("kOpen: mmap", errno);
    const uint8_t* head = static_cast<const uint8_t*>(at);
    printf("region head: %02x %02x %02x %02x ... %02x %02x %02x %02x\n", head[0], head[1], head[2],
           head[3], head[map_len - 4], head[map_len - 3], head[map_len - 2], head[map_len - 1]);
    munmap(at, map_len);
    close(region);
    close(fd);  // The host sees this connection end: its cleanup is the next round's kOpen.
    printf("round %d: PASS\n", round);
  }
  printf("PROBE_PASS\n");
  return 0;
}