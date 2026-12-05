"""Download and safely extract raw dataset archives."""

from __future__ import annotations

import hashlib
import shutil
import sys
import tarfile
import urllib.request
import zipfile

from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlparse

from ..paths import RAW_ROOT


@dataclass(frozen=True)
class DatasetSpec:
    key: str
    title: str
    license: str
    homepage: str
    url: str | None = None
    archive: str | None = None
    approx_size: str = "unknown"
    manual: bool = False
    note: str = ""


DATASETS: dict[str, DatasetSpec] = {
    "hagrid-sample": DatasetSpec(
        key="hagrid-sample",
        title="HaGRID Sample 30k 384p",
        license="CC BY-SA 4.0",
        homepage="https://huggingface.co/datasets/cj-mills/hagrid-sample-30k-384p",
        url=(
            "https://huggingface.co/datasets/cj-mills/hagrid-sample-30k-384p/"
            "resolve/main/hagrid-sample-30k-384p.zip"
        ),
        archive="hagrid-sample-30k-384p.zip",
        approx_size="~1.0 GB",
        note="Extract and pass the folder containing ann_train_val/ to prepare.",
    ),
    "ipn": DatasetSpec(
        key="ipn",
        title="IPN Hand",
        license="CC BY 4.0",
        homepage="https://gibranbenitez.github.io/IPN_Hand/",
        approx_size="~5.0 GB",
        manual=True,
        note=(
            "Raw videos. Use prepare ipn with the official videos and IPN HandS "
            "landmarks; the helper downloader is scripts/sources/exporters/ipn_download.py."
        ),
    ),
    "coco": DatasetSpec(
        key="coco",
        title="COCO (background negatives)",
        license="see site",
        homepage="https://cocodataset.org/#download",
        approx_size="tens of GB",
        manual=True,
        note="Only needed when rebuilding the prebuilt negative manifests.",
    ),
    "lfw": DatasetSpec(
        key="lfw",
        title="LFW (background negatives)",
        license="research use",
        homepage="http://vis-www.cs.umass.edu/lfw/",
        approx_size="~173 MB",
        manual=True,
        note="Only needed when rebuilding the prebuilt negative manifests.",
    ),
    "ami": DatasetSpec(
        key="ami",
        title="AMI close-up (hard negatives)",
        license="CC BY 4.0",
        homepage="https://groups.inf.ed.ac.uk/ami/download/",
        approx_size="varies",
        manual=True,
        note="The AMI fetch exporter can download the selected close-up videos.",
    ),
}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _download_file(url: str, target: Path, expected_sha256: str | None) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    request = urllib.request.Request(
        url, headers={"User-Agent": "trackrhythm-dataset/1.0"}
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response, part.open("wb") as handle:
            total = int(response.headers.get("Content-Length") or 0)
            done = 0
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                handle.write(chunk)
                done += len(chunk)
                if total:
                    print(
                        f"\r  {done * 100 / total:5.1f}%  "
                        f"{done / 1e6:8.1f} / {total / 1e6:.1f} MB",
                        end="",
                    )
            if total:
                print()
        part.replace(target)
    except BaseException:
        part.unlink(missing_ok=True)
        raise

    if expected_sha256:
        actual = _sha256(target)
        if actual.lower() != expected_sha256.lower():
            target.unlink(missing_ok=True)
            raise ValueError(
                f"sha256 mismatch: expected {expected_sha256}, got {actual}"
            )


def _archive_kind(archive: Path) -> str | None:
    name = archive.name.lower()
    if name.endswith(".zip"):
        return "zip"
    if name.endswith((
        ".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz", ".txz",
    )):
        return "tar"
    return None


def _safe_target(destination: Path, name: str) -> Path:
    target = (destination / name).resolve()
    if target != destination and destination not in target.parents:
        raise ValueError(f"unsafe archive member: {name}")
    return target


def _safe_extract_zip(archive: Path, destination: Path) -> None:
    destination = destination.resolve()
    with zipfile.ZipFile(archive) as bundle:
        for member in bundle.infolist():
            target = _safe_target(destination, member.filename)
            if member.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with bundle.open(member) as source, target.open("wb") as handle:
                shutil.copyfileobj(source, handle)


def _safe_extract_tar(archive: Path, destination: Path) -> None:
    destination = destination.resolve()
    with tarfile.open(archive, "r:*") as bundle:
        members = []
        for member in bundle.getmembers():
            _safe_target(destination, member.name)
            if member.issym() or member.islnk():
                raise ValueError(f"archive links are not supported: {member.name}")
            members.append(member)
        bundle.extractall(destination, members=members)


def _extract_archive(archive: Path, destination: Path) -> None:
    kind = _archive_kind(archive)
    if kind == "zip":
        _safe_extract_zip(archive, destination)
    elif kind == "tar":
        _safe_extract_tar(archive, destination)
    else:
        raise ValueError(
            f"unsupported archive format: {archive.name}; extract it manually"
        )


def _single_root(destination: Path, ignore: set[Path] | None = None) -> Path:
    ignored = {path.resolve() for path in (ignore or set())}
    entries = [
        entry for entry in destination.iterdir()
        if entry.resolve() not in ignored
    ]
    if len(entries) == 1 and entries[0].is_dir():
        return entries[0]
    for entry in entries:
        if not entry.is_dir():
            continue
        if (entry / "ann_train_val").is_dir() or (entry / "hagrid_30k").is_dir():
            return entry
    return destination


def _prepare_hint(root: Path) -> None:
    print("\nNext:")
    print(
        "  python -m dl_model.datasets.online_datasets prepare hagrid-sample "
        f'--hagrid "{root}" --force'
    )
    print("  python -m dl_model.datasets.online_datasets build --force")


def _print_dataset_list() -> None:
    print(f"{'KEY':<16} {'SIZE':<12} {'LICENSE':<14} SOURCE")
    for spec in DATASETS.values():
        marker = "  (manual)" if spec.manual else ""
        print(
            f"{spec.key:<16} {spec.approx_size:<12} "
            f"{spec.license:<14} {spec.homepage}{marker}"
        )


def _print_manual_hint(spec: DatasetSpec) -> None:
    print(f"{spec.title} requires manual download.")
    print(f"  license:  {spec.license}")
    print(f"  homepage: {spec.homepage}")
    if spec.note:
        print(f"  note:     {spec.note}")
    print("\nDownload the archive, then rerun with:")
    print(
        "  python -m dl_model.datasets.online_datasets download "
        f"{spec.key} --url <archive-or-url> --yes"
    )


def download_dataset(args) -> int:
    spec = DATASETS[args.dataset]
    destination = (
        Path(args.dest).expanduser() if args.dest else RAW_ROOT / spec.key
    )
    source = args.url or spec.url

    if source is None:
        _print_manual_hint(spec)
        return 1

    source_path = Path(source).expanduser()
    is_local = source_path.exists()
    if is_local and source_path.is_dir():
        print(f"dataset directory: {source_path}")
        _prepare_hint(source_path)
        return 0

    if is_local and destination.resolve() in source_path.resolve().parents:
        print(
            "error: local source is inside --dest; move it outside first",
            file=sys.stderr,
        )
        return 1

    if args.dry_run:
        print(f"dataset:    {spec.title}")
        print(f"license:    {spec.license}")
        print(f"source:     {source}")
        print(f"destination:{destination}")
        print(f"extract:    {not args.no_extract}")
        return 0

    if destination.exists() and (
        not destination.is_dir() or any(destination.iterdir())
    ):
        if not args.force:
            print(
                f"error: {destination} is not empty; pass --force to replace it",
                file=sys.stderr,
            )
            return 1
        if destination.is_dir():
            shutil.rmtree(destination)
        else:
            destination.unlink()
    destination.mkdir(parents=True, exist_ok=True)

    if is_local:
        archive = destination / source_path.name
        if source_path.resolve() != archive.resolve():
            shutil.copy2(source_path, archive)
        print(f"using local archive: {source_path}")
        if args.sha256:
            actual = _sha256(archive)
            if actual.lower() != args.sha256.lower():
                archive.unlink(missing_ok=True)
                raise ValueError(
                    f"sha256 mismatch: expected {args.sha256}, got {actual}"
                )
    else:
        if not args.yes:
            if not sys.stdin.isatty():
                print(
                    "error: refusing to download without --yes",
                    file=sys.stderr,
                )
                return 1
            answer = input(
                f"Download {spec.title} ({spec.approx_size}) from {source}? [y/N] "
            )
            if answer.strip().lower() not in {"y", "yes"}:
                return 1
        archive_name = (
            spec.archive
            if source == spec.url and spec.archive
            else (unquote(urlparse(source).path).rsplit("/", 1)[-1] or "download.bin")
        )
        archive = destination / archive_name
        print(f"downloading {spec.title} ...")
        _download_file(source, archive, args.sha256)
        print(f"saved {archive}")

    if args.no_extract:
        print(f"\narchive: {archive}")
        print("extract it manually, then run prepare hagrid-sample --hagrid <extracted-root>")
        return 0

    print(f"extracting {archive.name} ...")
    _extract_archive(archive, destination)
    if not args.keep_archive:
        archive.unlink(missing_ok=True)

    root = _single_root(destination, ignore={archive})
    print(f"\nready: {root}")
    if spec.key == "hagrid-sample":
        _prepare_hint(root)
    else:
        print(f"note: {spec.note}")
    return 0


def cmd_download(args) -> int:
    if args.list:
        _print_dataset_list()
        return 0
    dataset = args.dataset or args.dataset_option
    if not dataset:
        print("error: dataset is required (or use --list)", file=sys.stderr)
        return 2
    args.dataset = dataset
    try:
        return download_dataset(args)
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile, tarfile.TarError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
