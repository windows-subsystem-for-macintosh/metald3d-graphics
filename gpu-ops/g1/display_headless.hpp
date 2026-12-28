// SPDX-License-Identifier: GPL-3.0-or-later
//
// The headless end of the display link, for a Linux host with no display receiver
// (WSM): the interface gpu-host.cpp takes from display_out.hpp, with nothing of
// Android's in it — no AImageReader, no AHardwareBuffer, no ANativeWindow, no NDK.
//
// A headless host is started without --display, so main() never calls start() and
// Host::start() takes a null display: every path below answers what a display that
// shows nothing answers. The host's present() returns kIOReturnUnsupported where
// nothing takes its pictures (gpu-host.cpp), and the kernel's own present then lets
// the panel link read the surfaces' pages itself; no picture is faked as drawn, and
// no release as released. This is the first version's display, per the WSM GPU plan;
// a Linux display receiver, when one is wanted, replaces this file's use, not it.

#pragma once

#include <chrono>
#include <cstdint>
#include <string>

#include "display_link.h"  // kernel/display_link.h: display_clamp_period_ns and the link's
                           // types, which display_out.hpp would carry in on Android.
#include "gpu_link.h"

class DisplayOut {
 public:
  explicit DisplayOut(void (*say)(const char* fmt, ...)) : say_(say) {}

  // Never started: a headless host carries no --display. A display that cannot start
  // reports the failure; so does this one.
  bool start(uint32_t width, uint32_t height, const std::string& relay) {
    (void)say_;
    (void)width;
    (void)height;
    (void)relay;
    return false;
  }

  void* window() const { return nullptr; }
  uint32_t width() const { return 0; }
  uint32_t height() const { return 0; }
  int64_t display_period_ns() const { return 0; }

  // Nothing is on a glass: the app shows nothing, and stays showing nothing.
  bool showing() const { return false; }
  bool wait_until_showing(std::chrono::milliseconds timeout) {
    (void)timeout;
    return false;
  }

  using ReleaseFn = void (*)(void* ctx, uint64_t name, uint64_t value);
  using AdmitFn = bool (*)(void* ctx, uint64_t name);
  void set_release_callback(ReleaseFn fn, void* ctx, AdmitFn admit = nullptr) {
    (void)fn;
    (void)ctx;
    (void)admit;
  }
  bool defer_release(uint64_t guest_period_ns, uint64_t name, uint64_t value) {
    (void)guest_period_ns;
    (void)name;
    (void)value;
    return false;  // The host signals the event itself (display_signal).
  }

  void begin_unname(uint64_t name) { (void)name; }
  void end_unname(uint64_t name) { (void)name; }

  void note_presented(uint32_t swap, uint64_t not_before_ns = 0) {
    (void)swap;
    (void)not_before_ns;
  }
  void forget_presented(uint32_t swap) { (void)swap; }
  void note_drawn(uint32_t swap) { (void)swap; }
  void hide() {}

  using Shown = idroid::gpulink::Shown;
  int take_shown(Shown* out, int max, uint64_t timeout_ms, unsigned feedback) {
    (void)out;
    (void)max;
    (void)timeout_ms;
    (void)feedback;
    return 0;  // No picture of one ever reached a glass.
  }

 private:
  void (*say_)(const char* fmt, ...);
};