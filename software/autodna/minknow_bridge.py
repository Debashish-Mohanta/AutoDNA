"""Hand-off from extraction to sequencing.

Library prep is MANUAL in Rev A, so the bridge does three things:
 1. writes a MinKNOW sample sheet mapping barcode -> sample alias,
 2. checks the flow-cell position is idle (minknow_api, optional),
 3. prints the exact start command / downstream analysis commands.

`pip install minknow_api` on the sequencing host (version must match MinKNOW).
"""
from __future__ import annotations
import csv


def write_sample_sheet(samples: list[dict], path: str, flow_cell_id: str, kit: str,
                       experiment_id: str) -> str:
    """MinKNOW sample-sheet CSV. Aliases must not start with 'barcode'."""
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["flow_cell_id", "kit", "experiment_id", "sample_id", "barcode", "alias"])
        for i, s in enumerate(samples):
            bc = s.get("barcode") or f"barcode{i + 1:02d}"
            w.writerow([flow_cell_id, kit, experiment_id, s["sample_id"], bc, s["sample_id"]])
    return path


def position_status(host: str = "localhost") -> list[str]:
    try:
        from minknow_api.manager import Manager
    except ImportError:
        return ["minknow_api not installed — skipped"]
    m = Manager(host=host)
    return [f"{p.name}: {p.state}" for p in m.flow_cell_positions()]


def start_hint(position: str, kit: str, experiment_id: str, sheet: str) -> str:
    return (
        "Start the run from MinKNOW UI (import the sample sheet) or, scripted, with ONT's example:\n"
        f"  python -m minknow_api.examples.start_protocol --position {position} --kit {kit} \\\n"
        f"      --experiment-group {experiment_id} --sample-sheet {sheet} ...\n"
        "  (flags differ between minknow_api releases: check --help first)")


def analysis_hint(kit: str, ref: str = "GRCh38.fa") -> str:
    dk = kit.replace(".", "-")     # dorado kit names use '-', e.g. SQK-NBD114-24
    return f"""Downstream (GPU host):
  dorado basecaller sup,5mCG_5hmCG pod5/ --kit-name {dk} > calls.bam
  dorado demux --no-classify --output-dir demux/ calls.bam
  for b in demux/*.bam; do
    nextflow run epi2me-labs/wf-human-variation --bam $b --ref {ref} --snp --sv --mod \\
        --sample_name $(basename $b .bam) -profile standard
  done
  (mouse lines: use GRCm39 and skip human-specific annotation)"""
