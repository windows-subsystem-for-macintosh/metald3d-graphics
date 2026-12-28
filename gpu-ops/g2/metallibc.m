// SPDX-License-Identifier: GPL-3.0-or-later

// metallibc: a .metallib from an MSL source with the runtime compiler alone — no Metal
// toolchain CLI (the MacBook's Xcode 27 lacks its MetalToolchain component). It compiles
// the source with newLibraryWithSource: (Apple's MTLCompilerService on this Mac, as the
// reference runs do), then answers the library's bytes the way the bundle's link route
// reads them (_MTLLibrary's libraryDataContents, an NSData of a .metallib of AIR —
// measured on macOS 27 and 26.6.1, reims-vgpu guest/bundle/src/RgfxMetalPrivate.h), and
// writes them to the output path. The guest's tests then embed those bytes and load them
// with newLibraryWithData:, as iDroid's scripts/build-guest.sh builds them: no shader
// compiler runs in the guest.
//   metallibc input.metal output.metallib
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <stdio.h>

@protocol RgfxMetalLibraryInternals
- (NSArray<NSString *> *)externFunctionNames;
- (nullable id<MTLFunction>)newExternFunctionWithName:(NSString *)name;
- (nullable NSData *)libraryDataContents;
@end

int main(int argc, const char **argv) {
  if (argc < 3) {
    printf("usage: metallibc input.metal output.metallib\n");
    return 2;
  }
  @autoreleasepool {
    NSString *source =
        [NSString stringWithContentsOfFile:[NSString stringWithUTF8String:argv[1]]
                                  encoding:NSUTF8StringEncoding
                                     error:nil];
    if (!source) {
      printf("metallibc: cannot read %s\n", argv[1]);
      return 1;
    }
    id<MTLDevice> device = MTLCreateSystemDefaultDevice();
    if (!device) {
      printf("metallibc: no Metal device\n");
      return 1;
    }
    NSError *error = nil;
    id<MTLLibrary> library = [device newLibraryWithSource:source options:nil error:&error];
    if (!library) {
      printf("metallibc: compile failed: %s\n", error.localizedDescription.UTF8String);
      return 1;
    }
    printf("metallibc: library class %s, %lu functions: %s\n",
           NSStringFromClass([library class]).UTF8String,
           (unsigned long)library.functionNames.count,
           [library.functionNames componentsJoinedByString:@", "].UTF8String);
    if (![library respondsToSelector:@selector(libraryDataContents)]) {
      printf("metallibc: the library does not answer libraryDataContents\n");
      return 3;
    }
    NSData *bytes = [(id<RgfxMetalLibraryInternals>)library libraryDataContents];
    if (bytes.length == 0) {
      printf("metallibc: libraryDataContents answered no bytes\n");
      return 3;
    }
    if (![bytes writeToFile:[NSString stringWithUTF8String:argv[2]] atomically:YES]) {
      printf("metallibc: cannot write %s\n", argv[2]);
      return 1;
    }
    printf("metallibc: wrote %lu bytes to %s\n", (unsigned long)bytes.length, argv[2]);
  }
  return 0;
}
