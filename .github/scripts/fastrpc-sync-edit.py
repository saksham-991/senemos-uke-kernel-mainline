#!/usr/bin/env python3
"""Sync the invoker dma-bufs around every fastrpc invoke.

The CPU and the DSP do not share caches. fastrpc_map_attach() maps the
invoker dma-buf once with dma_buf_map_attachment() and the mapping is then
reused for the lifetime of the map, but the buffer is ordinary cached
memory from /dev/dma_heap/system: CPU writes after the initial map are
invisible to the DSP, and DSP writes stay invisible to the CPU until the
cache is invalidated. That shows up as coherent-looking but wrong output
from the HTP (weights read stale, results read stale) even though the DSP
runs fine.

Sync every mapped buffer for the device before the RPC is sent and back
for the CPU after it completes. Idempotent; runs inside rpmbuild %%prep,
cwd = kernel source tree.
"""

MARK = "fastrpc_sync_maps"
p = "drivers/misc/fastrpc.c"

orig = open(p).read()
if MARK in orig:
    print("fastrpc map sync already applied")
    raise SystemExit(0)

anchor = "static int fastrpc_internal_invoke("
assert orig.count(anchor) == 1, "fastrpc_internal_invoke anchor not unique"

HELPER = """/*
 * The CPU and the DSP do not share caches. Invoker buffers are dma-bufs
 * mapped once in fastrpc_map_attach() and reused across invokes, so the
 * mapping done at map time is not enough: CPU writes after the map are
 * invisible to the DSP and DSP writes are invisible to the CPU until the
 * cache is invalidated. Sync every mapped buffer around each invoke.
 */
static void fastrpc_sync_maps(struct fastrpc_invoke_ctx *ctx, bool to_device)
{
\tstruct device *dev = ctx->fl->sctx->dev;
\tint i;

\tfor (i = 0; i < ctx->nscalars; i++) {
\t\tstruct fastrpc_map *map = ctx->maps[i];

\t\tif (!map || !map->table)
\t\t\tcontinue;
\t\tif (to_device)
\t\t\tdma_sync_sgtable_for_device(dev, map->table,
\t\t\t\t\t\t   DMA_BIDIRECTIONAL);
\t\telse
\t\t\tdma_sync_sgtable_for_cpu(dev, map->table,
\t\t\t\t\t\tDMA_BIDIRECTIONAL);
\t}
}

"""

after_args = """\terr = fastrpc_get_args(kernel, ctx);
\tif (err)
\t\tgoto bail;

\t/* make sure that all CPU memory writes are seen by DSP */
\tdma_wmb();
"""
assert orig.count(after_args) == 1, "get_args anchor not unique"
new_args = """\terr = fastrpc_get_args(kernel, ctx);
\tif (err)
\t\tgoto bail;

\t/* publish CPU writes (weights, inputs) to the DSP before it runs */
\tfastrpc_sync_maps(ctx, true);

\t/* make sure that all CPU memory writes are seen by DSP */
\tdma_wmb();
"""

after_wait = """\terr = fastrpc_wait_for_completion(ctx, kernel);
\tif (err)
\t\tgoto bail;

\t/* make sure that all memory writes by DSP are seen by CPU */
\tdma_rmb();
"""
assert orig.count(after_wait) == 1, "wait anchor not unique"
new_wait = """\terr = fastrpc_wait_for_completion(ctx, kernel);
\tif (err)
\t\tgoto bail;

\t/* make sure that all memory writes by DSP are seen by CPU */
\tdma_rmb();

\t/* invalidate CPU caches so DSP results are actually visible */
\tfastrpc_sync_maps(ctx, false);
"""

s = orig.replace(anchor, HELPER + anchor, 1)
s = s.replace(after_args, new_args, 1)
s = s.replace(after_wait, new_wait, 1)
open(p, "w").write(s)
print("fastrpc map sync applied")
