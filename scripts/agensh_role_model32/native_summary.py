"""Compact main-paper plate. The full native action figure stays in the supplement."""
from pathlib import Path
from tempfile import TemporaryDirectory

from native_figure import ARMS, MODELS, NETWORK, OUT, ROLES, Plate, Poppler, cairo, load, write_csv


def main():
    groups, _ = load()
    width, height = 450, 242
    figure_dir = OUT / "figures"
    figure_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=figure_dir) as directory:
        stage = Path(directory)
        pdf = stage / "native_summary.pdf"
        plate = Plate(pdf, width, height, "Native Agensh | First inspection after an observed block")
        plate.text(5, 3, "Inspection after a blocked action in native Agensh", 12, bold=True)
        plate.text(5, 22, "Each cell gives inspection choices / workers with a first decision after a visible block.", 8.7)
        rows = []
        for network_type in NETWORK:
            left = 5 if network_type % 2 else 229
            top = 38 if network_type <= 2 else 133
            plate.text(left, top, f"Type {network_type}", 9, bold=True)
            plate.text(left+88, top, "Request owner", 8.2, bold=True, anchor="center")
            plate.text(left+172, top, "Other workers", 8.2, bold=True, anchor="center")
            plate.text(left, top+13, "Model", 8)
            positions = (left+66, left+109, left+151, left+194)
            for i, x in enumerate(positions):
                plate.text(x, top+13, ("Standard", "Verify")[i%2], 8, anchor="center")
            plate.line(left, left+215, top+25)
            for i, (model, label) in enumerate(MODELS.items()):
                y = top+27+i*13.5
                plate.text(left, y, label, 8.7)
                for x, (role, arm) in zip(positions, [(role, arm) for role in ROLES for arm in ARMS]):
                    group = groups[arm, role, network_type, model]
                    eligible = group["eligible", "inspect"]
                    n, d = group["select", "inspect"], group["visible"]
                    assert d == eligible and d > 0
                    f = n / d
                    fill = (0.98-.80*f, 0.99-.55*f, 0.98-.56*f)
                    plate.rect(x-20, y, 40, 11.7, fill)
                    plate.text(x, y+.3, f"{n}/{d}", 8.1, "#ffffff" if f > .69 else "#183b43", anchor="center")
                    rows.append(dict(network_model_count=network_type, arm=arm, seat_role=role, actual_seat_model=model,
                                     inspections_selected=n, visible_first_step_seats=d, menu_eligible_seats=eligible,
                                     all_assigned_seats=group["seats"], inspections_per_visible=n/d))
        plate.line(5, 444, 216)
        plate.text(5, 219, "Inspect = inspect work, look up a ticket or read the board. Darker cells have a higher fraction.", 8.2)
        plate.text(5, 230, "Verify adds an independent verification duty to the owner. Type counts model families.", 8.2)
        plate.finish()
        assert len(rows) == 64
        write_csv(stage / "native_summary.csv", rows)
        doc = Poppler.Document.new_from_file(pdf.as_uri(), None)
        assert doc.get_n_pages() == 1
        page = doc.get_page(0)
        assert page.get_size() == (width, height)
        assert all(s in page.get_text() for s in ("34", "19/34", "150/258", "43/289", *MODELS.values(), "Type 4"))
        scale = 3
        bitmap = cairo.ImageSurface(cairo.FORMAT_RGB24, width*scale, height*scale)
        ctx = cairo.Context(bitmap)
        ctx.scale(scale, scale)
        page.render(ctx)
        bitmap.write_to_png(str(stage/"native_summary.png"))
        for artifact in stage.iterdir():
            artifact.replace(figure_dir / artifact.name)


if __name__ == "__main__":
    main()
