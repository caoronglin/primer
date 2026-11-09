# API 摘要 / API Documentation

> 状态：**参考** ｜ 更新：2026-11-05 ｜ 基线：v3.9.3
>
> 本页是**精选**端点摘要，不是完整 OpenAPI 导出。字段级契约见
> [runtime-contract.md](runtime-contract.md)；真实运行时的路由以服务当下的
> `/openapi.json` 与对应 Schema 为准。下表已按 `primer3/web/api/v1/` 的实际注册顺序核对过一遍。
>
> This page is a curated summary, not a full OpenAPI export. Field-level contracts live in
> [runtime-contract.md](runtime-contract.md); the authoritative route list is whatever the
> running service publishes at `/openapi.json`.

Primer3 Web Workbench exposes two API namespaces:

- **`/api/v1/*`** — Versioned v1 API (recommended for new clients)
- **`/api/*`** — Transitional legacy shims; new clients must use v1, and historical response shapes are not guaranteed

## Error Format

All errors follow problem+json style:

```json
{
  "status": "error",
  "error": {
    "code": "validation_error",
    "message": "Human-readable error message",
    "details": {...},
    "request_id": "uuid"
  }
}
```

## Request and upload limits

- `PRIMER_MAX_UPLOAD_SIZE` defaults to 8 GiB for persisted uploads.
- `PRIMER_MAX_PARSE_SIZE` defaults to 256 MiB for sequence, batch, and annotation; genome files larger than the parser limit use chunked upload
  parser inputs. Inputs are consumed in bounded chunks and requests exceeding
  this limit receive HTTP 413; the parse limit must not exceed the upload limit.
- Compressed uploads are additionally bounded by `PRIMER_MAX_EXPANDED_SIZE` (default 8 GiB of decompressed output) and `PRIMER_MAX_COMPRESSION_RATIO` (default 200 expanded/compressed bytes); the expanded limit must not be smaller than the parse limit.
- Chunked and direct multipart uploads enforce the configured upload limit.
- Job admission is bounded by `PRIMER_MAX_WORKERS + PRIMER_JOB_QUEUE_SIZE`; a saturated queue returns HTTP 429 with error code `job_queue_full`.
- `PRIMER_JOB_IO_WORKERS` and `PRIMER_JOB_EXTERNAL_WORKERS` limit indexing/upload and Bowtie/BLAST lanes independently.


> 2026-10-09 复核提示：本页为精选端点摘要，并非完整 OpenAPI 导出。
> 已核对字段/错误/异步状态请参见 [runtime-contract.md](runtime-contract.md)，
> 所有真实运行时 OpenAPI 路由以服务当下提供的 `/openapi.json` 与对应 Schema 为准。
> 单设计全基因组筛查现以 `screen_specificity` 为唯一开关（默认 `false` 即不排队）；字段语义以 [runtime-contract.md](runtime-contract.md) 为准，不得按理想文档误述。

## v1 Endpoints

### Health & Engine

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/v1/health` | Liveness check (always 200) |
| GET | `/api/v1/ready` | Readiness check (data dirs, engine) |
| GET | `/api/v1/engine` | Primer3 engine info and version |

### Primer3 Parameters

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/v1/primer3/params` | Parameter registry (categories + metadata) |
| POST | `/api/v1/primer3/run` | Low-level runner: `reverse_complement`, `calc_tm`, `calc_hairpin_tm`, `engine_info`, or `available_operations` |

### Design

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/v1/design` | Design primers (sequence + parameters) |

#### Staged specificity controls

The optional screening-prefilter and specificity-candidate request fields control the staged workflow when a reference genome is selected:

- specificity_prefilter_min_primer3_score (0–100, default 60): reject weaker Primer3 candidates before genome-wide screening.
- specificity_prefilter_min_validation_score (0–100, default 60): reject candidates below the composite quality score.
- specificity_candidate_multiplier (1–20, default 10): retain up to this many candidates per requested pair.
- specificity_candidate_cap (1–200, default 200): absolute cap passed to Bowtie/BLAST.
- bowtie_enabled (default false): opt in to a supplementary whole-genome Bowtie report; BLAST remains the only authority for real specificity scoring.

High thermodynamic-risk candidates are always excluded from specificity screening, and pairs reusing an identical primer sequence are ordered after sequence-diverse candidates. The response exposes the effective policy and counts under screening_prefilter.

### Thermodynamics

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/v1/thermo` | Tm/hairpin/dimer analysis (single or pair) |

### Sequence Operations

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/v1/sequence/analyze` | Sequence metrics (GC%, length, Ns, windows) |
| POST | `/api/v1/sequence/reverse-complement` | Reverse complement |
| POST | `/api/v1/sequence/extract` | Extract subsequence by coordinates |
| POST | `/api/v1/sequence/upload` | Upload and parse FASTA/FASTQ/plain |
| POST | `/api/v1/sequence/filter` | Preview strict ACGTN filtering |
| POST | `/api/v1/sequence/gc3` | GC fraction at the third codon position |
| POST | `/api/v1/sequence/translate` | Translate DNA in one reading frame (standard code) |
| POST | `/api/v1/sequence/orfs` | Find open reading frames on one/both strands |
| POST | `/api/v1/sequence/motifs` | Exact KMP motif search (0-based half-open coordinates) |

`max_hits` caps the merged, position-sorted hit list from both strands: the
response is always the lowest-position prefix, and `truncated=true` means only
trailing sites were dropped (never leading sites). Reverse-strand hits are
reported in forward-genomic 0-based half-open coordinates.

### Genome & Uploads

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/v1/genomes` | Direct multipart FASTA upload and indexing job |
| POST | `/api/v1/uploads` | Init chunked upload or direct multipart upload |
| POST | `/api/v1/uploads/{id}/chunks` | Upload one bounded raw-binary chunk (optional `X-Chunk-SHA256`) |
| POST | `/api/v1/uploads/{id}/complete` | Complete contiguous chunk set and start indexing |
| GET | `/api/v1/genomes` | List indexed genomes |
| GET | `/api/v1/genomes/{id}` | Get genome info |
| GET | `/api/v1/genomes/{id}/features` | Paginated features (CDS/ORF/annotations) for a coordinate window |
| GET | `/api/v1/genomes/{id}/feature-types` | Feature-type counts for the whole seqid/track (drives the type filter); old stores report `available: false` |
| GET | `/api/v1/genomes/{id}/region` | Extract a subsequence by coordinates |
| POST | `/api/v1/genomes/{id}/cds/extract` | Extract longest annotated CDS by exact `gene_id`; optional `transcript_id`; HTTP 202 and cancellable job |
| POST | `/api/v1/genomes/{id}/annotations` | Upload GFF3/GTF/BED annotation |
| POST | `/api/v1/genomes/{id}/repeat-annotations` | Attach repeat/TE annotation (separate track from reference features) |
| POST | `/api/v1/genomes/{id}/supporting-files` | Attach supporting files to an indexed genome |
| PATCH | `/api/v1/genomes/{id}` | Rename / update genome metadata |
| DELETE | `/api/v1/genomes/{id}` | Delete a genome; rejects with `409 resource_busy` while a background job holds it |
| POST | `/api/v1/genomes/from-sequence` | Create a template from a pasted sequence |
| DELETE | `/api/v1/uploads/{id}` | Abort a pending upload session and drop staged chunks |
| GET | `/api/v1/genome/resources` | Packaged reference manifests (version, files, sizes, SHA-256, demo flag) |
| POST | `/api/v1/genome/resources/{id}/install` | Install and index a bundled reference as a host job |
| POST | `/api/v1/promoters/design` | Design promoter primers for a CDS |

### Specificity

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/v1/specificity/blast/status` | BLAST+ availability (never reports a missing engine as a pass) |
| GET | `/api/v1/specificity/bowtie/status` | Bowtie 1 availability |
| POST | `/api/v1/specificity/local` | Single primer or pair pre-screen in a given template, both orientations, `max_mismatches` 0–5 |
| POST | `/api/v1/specificity/genome` | Start genome-wide specificity check job |
| POST | `/api/v1/specificity/blast` | Manual whole-genome or coordinate-centred BLAST job |
| POST | `/api/v1/specificity/bowtie` | Manual Bowtie request (supplementary evidence only) |

### Batch

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/v1/batch/design` | Submit batch design job (CSV/TSV/TXT/XLSX/XLSM upload or pasted text) |
| GET | `/api/v1/batch/{id}` | Batch job status and per-row failures |
| POST | `/api/v1/quality/analyze` | Primer-pair quality review, optional qPCR evidence |
| POST | `/api/v1/analysis/export` | Export a completed quality/thermo analysis as a workbook |
| GET | `/api/v1/exports/{job_id}` | Download job results (format=csv/tsv/xlsx/json) |

### Presets

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/v1/presets` | List all presets (built-in + custom) |
| POST | `/api/v1/presets` | Create custom preset |
| GET | `/api/v1/presets/{id}` | Get preset by ID |
| PATCH | `/api/v1/presets/{id}` | Update custom preset |
| DELETE | `/api/v1/presets/{id}` | Delete custom preset |

### Jobs

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/v1/jobs` | List recent jobs |
| GET | `/api/v1/jobs/queue` | Get worker, queue, and resource-lane utilization |
| GET | `/api/v1/jobs/{id}` | Get job status/result |
| POST | `/api/v1/jobs/{id}/cancel` | Cancel a running job |
| GET | `/api/v1/jobs/{id}/events` | SSE event stream for progress |

### Cloning & Synthesis

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/v1/cloning/enzymes` | Enzyme catalogue with a per-enzyme capability verdict (cut geometry this build can stand behind) |
| POST | `/api/v1/cloning/digest` | Virtual restriction digestion: sites, both strand cuts, fragment lengths; linear or circular |
| POST | `/api/v1/cloning/outward-design/jobs` | Circular outward amplification as a cancellable job (HTTP 202) |
| POST | `/api/v1/cloning/outward-design` | Synchronous variant of the same geometry |
| POST | `/api/v1/synthesis/optimize` | Codon/synthesis optimisation job: protein back-translation or CDS rewriting under a declarative constraint set |
| POST | `/api/v1/synthesis/jobs/{id}/save-template` | Save an optimised result as a derived template (FASTA with optimised + baseline records) |

Both extras are optional: without `cloning` / `synthesis` the endpoints report
`available: false` with the import error instead of an empty success.

### Local data & experimental

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/v1/local-data/catalog` | Browse a host directory for template import (blank `directory` uses the configured local data root) |
| POST | `/api/v1/methylation/design` | Methylation primer design — **experimental**, not part of the primary workflow |

## SSE Event Format

`GET /api/v1/jobs/{id}/events` returns `text/event-stream`:

```
event: status
data: {"job_id": "...", "status": "running", "progress": {"percent": 42, ...}}

event: progress
data: {"percent": 45, "stage": "Scanning sequence 3/10"}

: keepalive

event: completed
data: {"job_id": "...", "job_type": "...", "status": "completed", "progress": {"percent": 100, ...}, "error": null, "error_code": null, ...}
```

The initial frame is `status`; terminal frames are exactly one of `completed`,
`failed`, `cancelled`, or `interrupted`, followed by stream closure. Terminal frames carry the
same lifecycle snapshot as `GET /api/v1/jobs/{id}` but do **not** inline the result payload
(regression-locked by `tests/test_jobs_sse.py`); fetch the result and its archive metadata from
`GET /api/v1/jobs/{id}` after the terminal event. The stream does not currently provide event
IDs or replay missed progress after reconnect.

## Legacy API

The following legacy endpoints are transitional shims. Their historical response
shapes are not guaranteed; migrate integrations to the corresponding v1 endpoint.

| Method | Old Path | New Equivalent |
|--------|----------|---------------|
| GET | `/api/presets` | `/api/v1/presets` |
| GET | `/api/engine` | `/api/v1/engine` |
| POST | `/api/analyze` | `/api/v1/sequence/analyze` |
| POST | `/api/design` | `/api/v1/design` |
| POST | `/api/thermo` | `/api/v1/thermo` |
| POST | `/api/sequence/reverse-complement` | `/api/v1/sequence/reverse-complement` |
| POST | `/api/sequence/extract` | `/api/v1/sequence/extract` |
| POST | `/api/sequence/filter` | `/api/v1/sequence/filter` |


## Circular outward amplification

`POST /api/v1/cloning/outward-design/jobs` returns **202** with `{job_id, status}`.
Read the owned task at `GET /api/v1/jobs/{job_id}` or subscribe to `/events`;
`POST /api/v1/jobs/{job_id}/cancel` requests cooperative cancellation.
Cancellation is checked before and after the native call; a native call already
in progress runs to its next safe boundary. A task completed before cancellation
remains completed and cancellation returns false.

Provide exactly one source: `sequence` (ACGTN, up to 500,000 bases), or
`template_id` and optional `seqid` (required for a multi-record reference).
Declare circular topology through `operation`: `delete` with `start` and `end`,
or `linearize` with only `start`. Coordinates are **0-based half-open**;
`start > end` deletes clockwise across the origin. `forward_window` and
`reverse_window` default to 60 bp (20–5,000); `num_return` defaults to 3 (1–10).
Optional `forward_tail`, `reverse_tail` are literal 5′ tails; no overlap is inferred.
`product_size_range` accepts a single `min-max` range. The synchronous
`POST /api/v1/cloning/outward-design` remains available.

Results include `coordinate_system`, `transformation`, actual amplicon lengths,
original-circle segments, binding regions, annealing sequences and full oligos.
`position_constraint_enforced` describes the Primer3 window constraint only;
it does not represent whole-genome specificity screening. Engine coordinates
outside the windows or inconsistent binding sequences fail the task. Raw sequence,
coordinate, file access and form-controlled argument overrides are rejected.
