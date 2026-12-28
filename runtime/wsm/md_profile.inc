// SPDX-License-Identifier: GPL-3.0-or-later
// Called on the execution thread, where descriptors and push data are live.
static const char* md_key(struct lvp_shader* s) {
    return s && s->pipeline_nir ? s->pipeline_nir->md_key : "-";
}
static bool md_profile(struct rendering_state* s, const struct pipe_draw_start_count_bias* draw) {
    if (!getenv("METALD3D_PROFILE"))
        return false;
    static _Thread_local unsigned number;
    static _Thread_local FILE* log;
    if (!log) {
        log = fopen("/tmp/md-ir/shapes.log", "ae");
        if (!log)
            return false;
        setvbuf(log, NULL, _IOFBF, 32768);
    }
    if (++number > 180000)
        return false;
    const struct pipe_surface* surf = &s->framebuffer.cbufs[0];
    const struct pipe_rt_blend_state* rt = &s->blend_state.rt[0];
    const struct pipe_scissor_state* sc = &s->scissors[0];
    const struct pipe_viewport_state* vp = &s->viewports[0];
    fprintf(log,
            "%u %.16s %.16s %u %u %u %u %u %u %u %u %u %u %u %u %u %u,%u,%u,%u v%g,%g,%g,%g "
            "b%u:%u,%u,%u,%u,%u,%u,%u p%u\n",
            number, md_key(s->shaders[MESA_SHADER_VERTEX]), md_key(s->shaders[MESA_SHADER_FRAGMENT]),
            surf->texture ? surf->texture->width0 : 0, surf->texture ? surf->texture->height0 : 0,
            surf->format, s->color_att_count, s->ds_imgv != NULL, s->info.mode, s->info.index_size,
            draw->start, draw->count, s->info.instance_count, s->info.start_instance, s->velem.count,
            s->rast_samples, sc->minx, sc->miny, sc->maxx, sc->maxy, vp->scale[0], vp->scale[1],
            vp->translate[0], vp->translate[1], rt->blend_enable, rt->rgb_src_factor, rt->rgb_dst_factor,
            rt->rgb_func, rt->alpha_src_factor, rt->alpha_dst_factor, rt->alpha_func, rt->colormask,
            s->push_size[0]);
    if (number < 10 || number % 512 == 0)
        fflush(log);
    return false;
}
