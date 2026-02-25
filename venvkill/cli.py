"""venvkill CLI — npkill for Python."""

import sys
import json
from pathlib import Path
from typing import List, Optional

import typer
from rich.console import Console
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn
from rich.panel import Panel
from rich.prompt import Confirm
from rich.text import Text
from rich import box

from . import __version__
from .scanner import scan
from .analyzer import analyze
from .scorer import score_all
from .cleaner import (
    delete_envs, auto_clean, preview_deletion,
    empty_trash, TRASH_DIR
)
from .cache import scan_caches, clean_pip_cache, clean_cache_entry
from .utils import format_size

console = Console()
err_console = Console(stderr=True, style="bold red")

# ---------------------------------------------------------------------------
# BANNER
# ---------------------------------------------------------------------------

# BANNER = """
#  __   _____ _  ___   _____ ___ _    _
#  \ \ / / __| \| \ \ / / __|_ _| |  | |
#   \ V /| _|| .` |\ V /| _| | || |__| |__
#    \_/ |___|_|\_| \_/ |___|___|____|____|
# """


BANNER = r"""
██╗   ██╗███████╗███╗   ██╗██╗   ██╗██╗  ██╗██╗██╗     ██╗
██║   ██║██╔════╝████╗  ██║██╗   ██╗██║ ██╔╝██║██║     ██║
██║   ██║█████╗  ██╔██╗ ██║██╗   ██╗█████╔╝ ██║██║     ██║
╚██╗ ██╔╝██╔══╝  ██║╚██╗██║╚██╗ ██╔╝██╔═██╗ ██║██║     ██║
 ╚████╔╝ ███████╗██║ ╚████║ ╚████╔╝ ██║  ██╗██║███████╗███████╗
  ╚═══╝  ╚══════╝╚═╝  ╚═══╝  ╚═══╝  ╚═╝  ╚═╝╚═╝╚══════╝╚══════╝
"""




def print_banner():
    console.print(f"\n[bold italic red]{BANNER}[/]", highlight=False)
    console.print(
        
        f"[italic dim]Intelligent Environment Cleaner[/]  "
        f"[dim]v{__version__}[/]\n"
    )
    console.print(
        "  [bold]Commands[/]  [dim]›[/]  "
        "[bold red]scan[/]  "
        "[bold red]clean[/]  "
        "[bold red]cache[/]  "
        "[bold red]auto-clean[/]  "
        "[bold red]export[/]  "
        "[bold red]trash[/]\n"
    )
    console.print(
        "  [dim]Quick start:[/]  "
        "[green]venvkill scan[/]"
        "  [dim]|[/]  "
        "[green]venvkill clean --dry-run[/]"
        "  [dim]|[/]  "
        "[green]venvkill --help[/]"
    )
    console.print()
    console.rule(style="dim red")
    console.print("\n[bold cyan]venvkill[/bold cyan] [dim]• by ashoka0402[/dim]\n")


# ---------------------------------------------------------------------------
# APP
# ---------------------------------------------------------------------------

app = typer.Typer(
    name="venvkill",
    help="[bold green]venvkill[/] — Intelligent Python Environment Cleaner 🐍",
    add_completion=False,
    rich_markup_mode="rich",
    invoke_without_command=True,
)


def version_callback(value: bool):
    if value:
        print_banner()
        raise typer.Exit()


@app.callback()
def main(
    ctx: typer.Context,
    version: Optional[bool] = typer.Option(
        None, "--version", "-v",
        callback=version_callback, is_eager=True,
        help="Show version and exit."
    )
):
    if ctx.invoked_subcommand is None:
        print_banner()


# ---------------------------------------------------------------------------
# SCAN COMMAND
# ---------------------------------------------------------------------------

@app.command("scan")
def cmd_scan(
    path: Optional[str] = typer.Option(
        None, "--path", "-p",
        help="Custom scan path (defaults to home directory)."
    ),
    deep: bool = typer.Option(False, "--deep", "-d", help="Deep recursive scan."),
    project: bool = typer.Option(False, "--project", help="Scan current directory only."),
    sort_by: str = typer.Option(
        "score", "--sort", "-s",
        help="Sort by: score | size | days | name"
    ),
    no_conda: bool = typer.Option(False, "--no-conda", help="Skip conda detection."),
    no_poetry: bool = typer.Option(False, "--no-poetry", help="Skip poetry detection."),
    export: Optional[str] = typer.Option(
        None, "--json",
        help="Export results to a JSON file."
    ),
):
    """🔍 Scan for Python virtual environments."""

    print_banner()

    if project:
        roots = [Path.cwd()]
    elif path:
        roots = [Path(path).expanduser().resolve()]
    else:
        roots = [Path.home()]

    _run_scan_and_display(
        roots=roots,
        deep=deep,
        sort_by=sort_by,
        include_conda=not no_conda,
        include_poetry=not no_poetry,
        export_path=export,
    )


def _run_scan_and_display(
    roots, deep, sort_by, include_conda, include_poetry, export_path=None
) -> List[dict]:
    """Shared scan + display logic."""

    found_raw = []

    with Progress(
        SpinnerColumn(style="cyan"),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(bar_width=30, style="cyan", complete_style="green"),
        TaskProgressColumn(),
        console=console,
        transient=True,
    ) as progress:
        task = progress.add_task("[cyan]Scanning...", total=None)

        def on_found(env):
            found_raw.append(env)
            progress.update(
                task,
                description=f"[cyan]Found [bold]{len(found_raw)}[/] envs  [dim]›[/]  {env['path'].name}"
            )

        envs_raw = scan(
            roots,
            deep=deep,
            include_conda=include_conda,
            include_poetry=include_poetry,
            progress_callback=on_found,
        )

        progress.update(task, description="[yellow]Analyzing metadata...")
        analyzed = [analyze(e) for e in envs_raw]

    if not analyzed:
        console.print(
            Panel(
                "[yellow]No Python environments found in the scanned path.[/]\n"
                "[dim]Try: [green]venvkill scan --deep[/] or [green]venvkill scan --path /your/projects[/][/]",
                border_style="yellow",
                title="[yellow]No Results[/]",
            )
        )
        return []

    envs = score_all(analyzed)

    key_map = {
        "score": lambda e: e["score"],
        "size":  lambda e: e["size"],
        "days":  lambda e: e["days_unused"],
        "name":  lambda e: e["path"].name,
    }
    sort_fn = key_map.get(sort_by, key_map["score"])
    envs.sort(key=sort_fn, reverse=(sort_by != "name"))

    _display_table(envs)

    total_size = sum(e["size"] for e in envs)
    broken     = sum(1 for e in envs if e["broken"])
    inactive   = sum(1 for e in envs if e["inactive"])

    console.print(
        Panel(
            f"  [bold]Environments[/]  [cyan]{len(envs)}[/]    "
            f"[bold]Total Size[/]  [magenta]{format_size(total_size)}[/]    "
            f"[bold]Broken[/]  [red]{broken}[/]    "
            f"[bold]Inactive >90d[/]  [yellow]{inactive}[/]",
            title="[bold green]  ✦  Scan Complete  ✦  [/]",
            border_style="green",
            padding=(0, 2),
        )
    )

    if export_path:
        _export_json(envs, export_path)

    return envs


# ---------------------------------------------------------------------------
# CLEAN COMMAND
# ---------------------------------------------------------------------------

@app.command("clean")
def cmd_clean(
    path: Optional[str] = typer.Option(None, "--path", "-p", help="Root path to scan."),
    deep: bool = typer.Option(False, "--deep", "-d"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Simulate deletion, don't delete."),
    force: bool = typer.Option(False, "--force", help="Permanently delete (skip trash)."),
    select_all: bool = typer.Option(False, "--all", help="Select all environments."),
    min_score: Optional[float] = typer.Option(
        None, "--min-score", help="Only show envs with score >= threshold."
    ),
    export: Optional[str] = typer.Option(None, "--json"),
):
    """🗑️  Interactively select and delete environments."""

    print_banner()
    roots = [Path(path).expanduser().resolve() if path else Path.home()]
    envs = _run_scan_and_display(
        roots=roots, deep=deep,
        sort_by="score",
        include_conda=True, include_poetry=True,
        export_path=export,
    )

    if not envs:
        return

    if min_score is not None:
        envs = [e for e in envs if e["score"] >= min_score]
        if not envs:
            console.print(f"[yellow]No environments with score ≥ {min_score}[/]")
            return

    if select_all:
        targets = envs
    else:
        targets = _interactive_select(envs)

    if not targets:
        console.print("[yellow]No environments selected.[/]")
        return

    total_bytes, total_str = preview_deletion(targets)
    console.print(
        Panel(
            f"[bold]Selected:[/] [cyan]{len(targets)}[/] environments\n"
            f"[bold]Will free:[/] [green]{total_str}[/]",
            border_style="cyan",
            title="[bold]Deletion Preview[/]",
        )
    )

    if not dry_run:
        mode = "[red]PERMANENTLY[/]" if force else "[yellow]to trash[/]"
        if not Confirm.ask(f"Delete selected environments ({mode})?"):
            console.print("[yellow]Aborted.[/]")
            return

    results = delete_envs(targets, dry_run=dry_run, force=force)

    freed = 0
    for env, ok, msg in results:
        if ok:
            freed += env.get("size", 0)
            console.print(f"  [green]✓[/] {msg}")
        else:
            console.print(f"  [red]✗[/] {msg}")

    if not dry_run:
        console.print(f"\n[bold green]✦ Freed: {format_size(freed)}[/]")
        if not force:
            console.print(f"[dim]Trash: {TRASH_DIR}[/]")
            console.print("[dim]Run 'venvkill trash --empty' to permanently free space.[/]")


# ---------------------------------------------------------------------------
# CACHE COMMAND
# ---------------------------------------------------------------------------

@app.command("cache")
def cmd_cache(
    clean: bool = typer.Option(False, "--clean", help="Clean detected caches."),
    path: Optional[str] = typer.Option(None, "--path", "-p", help="Path to scan for __pycache__."),
):
    """📦 Detect and optionally clean Python caches."""

    print_banner()
    console.print("[bold cyan]Scanning for caches...[/]\n")

    scan_root = Path(path).expanduser().resolve() if path else Path.cwd()
    caches = scan_caches(scan_root=scan_root)

    if not caches:
        console.print("[yellow]No caches detected.[/]")
        return

    table = Table(
        title="[bold]Detected Caches[/]",
        box=box.ROUNDED,
        border_style="cyan",
        show_header=True,
        header_style="bold magenta",
        padding=(0, 1),
    )
    table.add_column("#", style="dim", width=4)
    table.add_column("Cache", style="cyan")
    table.add_column("Size", justify="right", style="bold magenta")
    table.add_column("Location", style="dim")

    for i, c in enumerate(caches, 1):
        loc = str(c.get("path", c.get("paths", ["?"])[0]))
        table.add_row(str(i), c["name"], c["size_str"], loc)

    console.print(table)
    total = sum(c["size"] for c in caches)
    console.print(f"\n[bold]Total cache size:[/] [bold magenta]{format_size(total)}[/]\n")

    if clean:
        if not Confirm.ask("Clean all detected caches?"):
            console.print("[yellow]Aborted.[/]")
            return

        freed = 0
        for c in caches:
            if c["name"] == "pip cache":
                console.print("[cyan]Running pip cache purge...[/]")
                ok = clean_pip_cache()
                if ok:
                    freed += c["size"]
                    console.print(f"  [green]✓[/] pip cache cleared ({c['size_str']})")
                else:
                    f = clean_cache_entry(c)
                    freed += f
            else:
                f = clean_cache_entry(c)
                freed += f
                console.print(f"  [green]✓[/] Cleaned {c['name']} ({format_size(f)})")

        console.print(f"\n[bold green]✦ Freed: {format_size(freed)}[/]")


# ---------------------------------------------------------------------------
# AUTO-CLEAN COMMAND
# ---------------------------------------------------------------------------

@app.command("auto-clean")
def cmd_auto_clean(
    days: int = typer.Option(180, "--days", help="Days of inactivity threshold."),
    path: Optional[str] = typer.Option(None, "--path", "-p"),
    dry_run: bool = typer.Option(False, "--dry-run"),
    force: bool = typer.Option(False, "--force"),
):
    """⚡ Auto-clean environments inactive beyond threshold (default: 180 days)."""

    print_banner()
    roots = [Path(path).expanduser().resolve() if path else Path.home()]
    console.print(f"[bold cyan]Auto-clean[/]  [dim]›[/]  removing envs unused > [bold]{days}[/] days\n")

    envs = _run_scan_and_display(
        roots=roots, deep=False,
        sort_by="days",
        include_conda=True, include_poetry=True,
    )

    if not envs:
        return

    results = auto_clean(envs, days_threshold=days, dry_run=dry_run, force=force)

    if not results:
        console.print(f"[green]✓ No environments inactive for > {days} days.[/]")
        return

    freed = 0
    for env, ok, msg in results:
        if ok:
            freed += env.get("size", 0)
            console.print(f"  [green]✓[/] {msg}")
        else:
            console.print(f"  [red]✗[/] {msg}")

    console.print(f"\n[bold green]✦ Total freed: {format_size(freed)}[/]")


# ---------------------------------------------------------------------------
# EXPORT COMMAND
# ---------------------------------------------------------------------------

@app.command("export")
def cmd_export(
    output: str = typer.Option("venvkill_report.json", "--output", "-o"),
    path: Optional[str] = typer.Option(None, "--path", "-p"),
    deep: bool = typer.Option(False, "--deep", "-d"),
):
    """📄 Export scan results to JSON."""

    print_banner()
    roots = [Path(path).expanduser().resolve() if path else Path.home()]
    envs = _run_scan_and_display(
        roots=roots, deep=deep,
        sort_by="score",
        include_conda=True, include_poetry=True,
        export_path=output,
    )
    if envs:
        console.print(f"[bold green]✓[/] Exported [cyan]{len(envs)}[/] environments to [bold]{output}[/]")


# ---------------------------------------------------------------------------
# TRASH COMMAND
# ---------------------------------------------------------------------------

@app.command("trash")
def cmd_trash(
    empty: bool = typer.Option(False, "--empty", help="Permanently delete all trashed envs."),
):
    """🗑️  Manage venvkill trash."""

    print_banner()

    if not TRASH_DIR.exists() or not list(TRASH_DIR.iterdir()):
        console.print(Panel("[green]Trash is empty.[/]", border_style="green", title="🗑️  Trash"))
        return

    items = list(TRASH_DIR.iterdir())
    console.print(Panel(
        "\n".join(f"  [dim]·[/] {item.name}" for item in items),
        title=f"[bold]🗑️  Trash[/]  [dim]({len(items)} items)[/]",
        border_style="yellow",
    ))

    if empty:
        if Confirm.ask(f"Permanently delete all {len(items)} trashed items?"):
            size, size_str = empty_trash()
            console.print(f"[bold green]✓ Freed {size_str}[/]")
    else:
        console.print(f"[dim]Run 'venvkill trash --empty' to permanently delete.[/]")


# ---------------------------------------------------------------------------
# HELPERS
# ---------------------------------------------------------------------------

def _row_style(env: dict) -> str:
    if env.get("broken"):
        return "red"
    if env.get("inactive"):
        return "yellow"
    return "green"


def _display_table(envs: List[dict]):
    table = Table(
        title="[bold]  Python Environments[/]",
        box=box.ROUNDED,
        border_style="blue",
        show_header=True,
        header_style="bold cyan",
        highlight=True,
        padding=(0, 1),
        show_lines=False,
    )

    table.add_column("ID",       style="dim",          width=4)
    table.add_column("Name",     max_width=22)
    table.add_column("Size",     justify="right")
    table.add_column("Python",   justify="center",     width=9)
    table.add_column("Pkgs",     justify="right",      width=6)
    table.add_column("Last Used",justify="right",      width=12)
    table.add_column("Score",    justify="right",      width=7)
    table.add_column("Type",     justify="center",     width=8)
    table.add_column("Status",   justify="center",     width=10)
    table.add_column("Path",     max_width=46,         no_wrap=True)

    for i, env in enumerate(envs, 1):
        days = env["days_unused"]
        if days == 0:
            days_str = "[green]today[/]"
        elif days < 365:
            days_str = f"{days}d ago"
        else:
            days_str = f"{days // 365}y {days % 365}d"

        if env.get("broken"):
            status = "[bold red]⚠ BROKEN[/]"
        elif env.get("inactive"):
            status = "[yellow]◌ IDLE[/]"
        else:
            status = "[green]● ACTIVE[/]"

        score_val = env['score']
        if score_val >= 10:
            score_str = f"[bold red]{score_val:.1f}[/]"
        elif score_val >= 5:
            score_str = f"[bold yellow]{score_val:.1f}[/]"
        else:
            score_str = f"[dim]{score_val:.1f}[/]"

        table.add_row(
            str(i),
            env["path"].name,
            f"[magenta]{env['size_str']}[/]",
            env["python_version"],
            str(env["package_count"]),
            days_str,
            score_str,
            env["type"],
            status,
            str(env["path"]),
            style=_row_style(env),
        )

    console.print()
    console.print(table)
    console.print()
    console.print(
        "  [dim]Legend:[/]  [green]●[/] Active  "
        "[yellow]◌[/] Inactive >90d  "
        "[red]⚠[/] Broken  "
        "[dim]│[/]  "
        "[red]Score ≥10[/]  [yellow]Score ≥5[/]  [dim]Score <5[/]"
    )
    console.print()


def _interactive_select(envs: List[dict]) -> List[dict]:
    console.print(
        Panel(
            "[dim]Enter IDs separated by commas, or type [bold]all[/] to select everything.\n"
            "Example: [cyan]1,3,5[/]  or  [cyan]all[/][/]",
            title="[bold]Select Environments to Delete[/]",
            border_style="cyan",
        )
    )
    console.print("[bold cyan]›[/] ", end="")
    raw = input().strip()

    if raw.lower() == "all":
        return envs

    selected = []
    for token in raw.split(","):
        token = token.strip()
        if not token:
            continue
        try:
            idx = int(token) - 1
            if 0 <= idx < len(envs):
                selected.append(envs[idx])
            else:
                console.print(f"  [yellow]ID {token} out of range, skipping.[/]")
        except ValueError:
            console.print(f"  [yellow]Invalid ID '{token}', skipping.[/]")

    return selected


def _export_json(envs: List[dict], path: str):
    data = []
    for e in envs:
        data.append({
            "path":          str(e["path"]),
            "type":          e["type"],
            "size_bytes":    e["size"],
            "size":          e["size_str"],
            "python_version":e["python_version"],
            "package_count": e["package_count"],
            "days_unused":   e["days_unused"],
            "broken":        e["broken"],
            "inactive":      e["inactive"],
            "score":         e["score"],
            "last_modified": e["last_modified"].isoformat(),
        })
    with open(path, "w") as f:
        json.dump(data, f, indent=2)
    console.print(f"[dim]→ Exported to {path}[/]")


if __name__ == "__main__":
    app()