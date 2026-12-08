"""샘플 PDF 페이지를 화면용 PNG로 렌더링한다."""

from pathlib import Path

from parser_router.eval.collect import read_samples


def render_pages(data_dir: Path, samples: Path, out_dir: Path) -> list[Path]:
    import pypdfium2 as pdfium

    image_dir = out_dir / "pages"
    image_dir.mkdir(parents=True, exist_ok=True)
    rendered = []
    for source in read_samples(samples, data_dir):
        document = pdfium.PdfDocument(source)
        page = document[0]
        width, _ = page.get_size()
        bitmap = page.render(scale=1000 / width)
        path = image_dir / f"{source.stem}-p1.png"
        bitmap.to_pil().save(path, format="PNG")
        rendered.append(path)
        document.close()
    return rendered
