"""Command-line entry point for Evidence Atlas."""

import click


@click.group()
@click.version_option(package_name="evidence-atlas", prog_name="eatlas")
def main() -> None:
    """Capture source evidence and verify citations."""
