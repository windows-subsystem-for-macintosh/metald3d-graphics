// SPDX-License-Identifier: GPL-3.0-or-later
// Queue-side cache keys reflect the optimized, specialized IR, not a guessed entry name.
#include "nir/nir_serialize.h"
#include "util/mesa-blake3.h"
#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>
static void md_shader_ready(struct lvp_pipeline_nir* n) {
    n->md_key[0] = 0;
    nir_shader* s = n->nir;
    if (!s || (s->info.stage != MESA_SHADER_VERTEX && s->info.stage != MESA_SHADER_FRAGMENT))
        return;
    struct blob b;
    blob_init(&b);
    nir_serialize(&b, s, true);
    if (!b.out_of_memory) {
        blake3_hash hash;
        _mesa_blake3_compute(b.data, b.size, hash);
        _mesa_blake3_format(n->md_key, hash);
    }
    blob_finish(&b);
    if (!n->md_key[0] || !getenv("METALD3D_PROFILE"))
        return;
    // Private, opt-in compiler work files. No application buffers, uniforms or pixels.
    char path[160];
    snprintf(path, sizeof path, "/tmp/md-ir/%s.nir", n->md_key);
    int fd = open(path, O_WRONLY | O_CLOEXEC | O_NOFOLLOW | O_CREAT | O_EXCL, 0600);
    if (fd < 0)
        return;
    FILE* out = fdopen(fd, "w");
    if (!out) {
        close(fd);
        return;
    }
    nir_shader* copy = nir_shader_clone(NULL, s);
    nir_print_shader(copy, out);
    ralloc_free(copy);
    fclose(out);
}
