"""A command line as text that reads the same on every Python version: its commands and options.

A project keeps this text for its `COMMANDS.parser()` and tests against it, so that a change to what a
person types, from the project or the library, is seen and reviewed:

    assert describe(COMMANDS.parser(), "tool") == EXPECTED.read_text()
"""
import argparse


def describe(parser: argparse.ArgumentParser, name: str) -> str:
    lines, subcommands = [name], []
    for action in parser._actions:
        if isinstance(action, argparse._HelpAction):
            continue
        if isinstance(action, argparse._SubParsersAction):
            subcommands = list(action.choices.items())
            continue
        parts = [" ".join(action.option_strings) or action.dest,
                 type(action).__name__.strip("_"), f"dest={action.dest}"]
        if action.nargs is not None:
            parts.append(f"nargs={action.nargs}")
        if action.metavar is not None:
            parts.append(f"metavar={action.metavar}")
        if action.type is not None:
            parts.append(f"type={getattr(action.type, '__name__', action.type)}")
        if action.default not in (None, False) and action.dest != "project_root":  # the current folder
            parts.append(f"default={action.default}")
        if action.help:
            parts.append(f"help={action.help}")
        lines.append("    " + " | ".join(parts))
    for group in parser._mutually_exclusive_groups:
        lines.append("    only one of: " + ", ".join(action.option_strings[0] for action in group._group_actions))
    return "\n".join(lines) + "\n" + "".join("\n" + describe(sub, f"{name} {word}") for word, sub in subcommands)
