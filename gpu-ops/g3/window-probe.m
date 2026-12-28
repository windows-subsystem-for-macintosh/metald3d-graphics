// SPDX-License-Identifier: GPL-3.0-or-later

// The WSM G3 pre-login window probe (wsm-logs/WSM-G3-Window-2026-12-25.md §4).
// Runs as a system-domain LaunchDaemon (this guest's launchd shows no
// LoginWindow session domain, so a LoginWindow agent is never loaded): a small
// solid-colour borderless window that never takes focus, changes colour at
// 2 s and exits at 10 s. It separates the failures: no window-server
// connection from this context, a window that is never composed, and frames
// that are composed but never returned to the panel.
//
// v1 ran the whole sequence at boot+1 s, before WindowServer had registered:
// its connection attempts failed ("invalid dest … was port 0"), screens stayed
// 0, the window list stayed NULL, and [app run] then never served its timers.
// v2 polled screens/CGMainDisplayID for 60 s after that failed init and the
// connection stayed sticky: AppKit does not reconnect on its own. v3 tried to
// wait for the registration before the first AppKit call, but the bootstrap
// symbol is absent from the guest (dlsym: "bootstrap_lookup symbol absent")
// and CGMainDisplayID stays 0 without a connection, so its wait never fired.
// v4 therefore uses a plain 40 s delay: WindowServer registers seconds after
// launchd spawns it (the probe round's own logs put its IOKit start-up at
// +3 s, loginwindow's successful SkyLight retry at +16 s), so by +41 s the
// first AppKit call meets a registered window server. A background watchdog
// ends the probe if the event loop stops serving after the connection.
//
// Every step appends one line to stderr (flushed) and to
// /tmp/wsm-window-probe.log inside the guest root, so the evidence survives
// regardless of which channel the session provides. Exit codes: 0 done,
// 4 watchdog, 5 no screens after the delay and recheck.
//
// Build on a Mac with the G2 flow (see gpu-ops/g3/g3-mac-window-probe.sh):
// xcrun -sdk macosx clang -arch arm64e -mmacosx-version-min=26.0 -O1 -g \
//   -fobjc-arc -framework AppKit -framework CoreGraphics \
//   window-probe.m -o wsm-window-probe
#import <AppKit/AppKit.h>
#import <CoreGraphics/CoreGraphics.h>
#include <stdio.h>
#include <pthread.h>
#include <sys/time.h>
#include <unistd.h>

static FILE *g_log_file;
static double g_start;
static volatile int g_connected;

static double now_s(void) {
  struct timeval tv;
  gettimeofday(&tv, NULL);
  return (double)tv.tv_sec + (double)tv.tv_usec / 1e6;
}

// One line to stderr and to the guest log file, each flushed immediately.
static void probe_log(NSString *format, ...) {
  va_list args;
  va_start(args, format);
  NSString *line = [[NSString alloc] initWithFormat:format arguments:args];
  va_end(args);
  fprintf(stderr, "window-probe: %s\n", line.UTF8String);
  fflush(stderr);
  if (!g_log_file) g_log_file = fopen("/tmp/wsm-window-probe.log", "a");
  if (g_log_file) {
    fprintf(g_log_file, "%.3f window-probe: %s\n", now_s() - g_start, line.UTF8String);
    fflush(g_log_file);
  }
}

// Ends the probe if the event loop stops serving after the connection (v1 hung
// inside [app run] after a failed window-server connection and never ran its
// timers). Times from the connection; 45 s covers the 20 s screen recheck plus
// the 10 s window phase with margin.
static void *watchdog(void *unused) {
  (void)unused;
  double connected_at = 0;
  for (;;) {
    usleep(500 * 1000);
    if (!g_connected) continue;
    if (connected_at == 0) {
      connected_at = now_s();
    } else if (now_s() - connected_at > 45.0) {
      probe_log(@"watchdog: 45 s after the window-server connection, forcing exit");
      exit(4);
    }
  }
  return NULL;
}

// The window list of this GUI session, compared per owner. A NULL list (no
// connection to the window server) is reported apart from a valid empty one.
static void report_window_list(pid_t self) {
  CFArrayRef list = CGWindowListCopyWindowInfo(kCGWindowListOptionAll |
                                                   kCGWindowListExcludeDesktopElements,
                                               kCGNullWindowID);
  if (!list) {
    probe_log(@"window-list=NULL (no window server connection for this session)");
    return;
  }
  NSUInteger total = CFArrayGetCount(list);
  NSMutableDictionary<NSString *, NSNumber *> *byOwner = [NSMutableDictionary dictionary];
  for (NSDictionary *info in CFBridgingRelease(list)) {
    NSString *owner = info[(id)kCGWindowOwnerName];
    if (![owner isKindOfClass:NSString.class]) continue;
    byOwner[owner] = @(byOwner[owner].unsignedIntegerValue + 1);
    if ([info[(id)kCGWindowOwnerPID] unsignedIntValue] == (unsigned)self) {
      NSDictionary *bounds = info[(id)kCGWindowBounds];
      probe_log(@"own window number=%u owner=%@ bounds=%@ layer=%ld",
                [info[(id)kCGWindowNumber] unsignedIntValue], owner,
                bounds[@"NSWidth"] && bounds[@"NSHeight"]
                    ? [NSString stringWithFormat:@"%.0fx%.0f@%.0f,%.0f",
                       [bounds[@"NSWidth"] doubleValue], [bounds[@"NSHeight"] doubleValue],
                       [bounds[@"NSX"] doubleValue], [bounds[@"NSY"] doubleValue]]
                    : @"unavailable",
                (long)[info[(id)kCGWindowLayer] longValue]);
    }
  }
  probe_log(@"window-list: total=%lu loginwindow=%@ WindowServer=%@ self=%@",
            (unsigned long)total, byOwner[@"loginwindow"] ?: @"0",
            byOwner[@"WindowServer"] ?: @"0", byOwner[@"wsm-window-probe"] ?: @"0");
}

int main(void) {
  g_start = now_s();
  probe_log(@"start pid=%d ppid=%d", getpid(), getppid());
  pthread_t watchdog_thread;
  pthread_create(&watchdog_thread, NULL, watchdog, NULL);
  // The connection is sticky per process: the first SkyLight contact decides.
  // Wait past WindowServer's start-up and check-in before making it.
  probe_log(@"initial delay 40 s before the first AppKit call");
  sleep(40);
  @autoreleasepool {
    NSApplication *app = NSApplication.sharedApplication;
    probe_log(@"nsapplication initialized");
    [app setActivationPolicy:NSApplicationActivationPolicyRegular];

    g_connected = 1;
    NSArray<NSScreen *> *ready = NSScreen.screens;
    probe_log(@"after registration: screens=%lu mainDisplay=%u",
              (unsigned long)ready.count, CGMainDisplayID());
    for (int i = 0; ready.count == 0 && i < 40; ++i) {
      usleep(500 * 1000);
      ready = NSScreen.screens;
      if (i % 10 == 9) {
        probe_log(@"rechecking after init: %d s (screens=%lu mainDisplay=%u)",
                  (i + 1) / 2, (unsigned long)ready.count, CGMainDisplayID());
      }
    }
    if (ready.count == 0) {
      report_window_list(getpid());
      probe_log(@"exiting: no screens 20 s after init");
      return 5;
    }

    NSArray<NSScreen *> *screens = NSScreen.screens;
    probe_log(@"screens=%lu", (unsigned long)screens.count);
    NSRect placement = NSMakeRect(100, 100, 280, 180);
    for (NSUInteger i = 0; i < screens.count; ++i) {
      NSScreen *screen = screens[i];
      probe_log(@"screen[%lu] frame=%@ main=%d", (unsigned long)i,
                NSStringFromRect(screen.frame), screen == NSScreen.mainScreen);
      if (screen == NSScreen.mainScreen) {
        // The top-right corner: away from the centred credential fields.
        placement = NSMakeRect(NSMaxX(screen.frame) - 300, NSMaxY(screen.frame) - 200,
                               280, 180);
      }
    }
    if (!NSScreen.mainScreen) probe_log(@"warning: no main screen");

    NSWindow *window = [[NSWindow alloc]
        initWithContentRect:placement
                  styleMask:NSWindowStyleMaskBorderless
                    backing:NSBackingStoreBuffered
                      defer:NO];
    window.releasedWhenClosed = NO;
    window.ignoresMouseEvents = YES;
    window.hasShadow = NO;
    window.canBecomeVisibleWithoutLogin = YES;
    window.backgroundColor =
        [NSColor colorWithCalibratedRed:0.75 green:0.1 blue:0.1 alpha:1.0];
    probe_log(@"window created ptr=%p canBecomeVisibleWithoutLogin=%d "
              @"ignoresMouseEvents=%d frame=%@",
              window, window.canBecomeVisibleWithoutLogin, window.ignoresMouseEvents,
              NSStringFromRect(window.frame));

    report_window_list(getpid());

    [window orderFrontRegardless];
    probe_log(@"orderFrontRegardless returned");
    report_window_list(getpid());

    __attribute__((objc_precise_lifetime)) id keep = window;

    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(2.0 * NSEC_PER_SEC)),
                   dispatch_get_main_queue(), ^{
      window.backgroundColor =
          [NSColor colorWithCalibratedRed:0.1 green:0.7 blue:0.15 alpha:1.0];
      probe_log(@"color changed to green at t=2s");
    });
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(10.0 * NSEC_PER_SEC)),
                   dispatch_get_main_queue(), ^{
      report_window_list(getpid());
      probe_log(@"exiting at t=10s");
      [NSApp terminate:nil];
    });

    [app run];
    probe_log(@"event loop returned");
  }
  return 0;
}
