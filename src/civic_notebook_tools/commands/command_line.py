"""Command groups, and the command line that a project assembles from them.

A project lists the groups it wants, as objects. Groups do not see each other's methods or
attributes; give two groups something they share, such as the report registry, through their
constructors. Change a group by subclassing it.

    COMMANDS = CommandLine([ProjectSnapshot()], prog="tool")
    COMMANDS.main(["snapshot", "capture"])   # the `capture` command of the snapshot group
    COMMANDS.run_group("snapshot", ["capture"])  # the same, when the group is a program of its own
"""
import argparse


class CommandGroup:
    """One group of related commands. A subclass sets `name` and implements `configure` and `run`."""

    name: str
    summary: str | None = None  # the line shown for the group in a command line's help
    description: str | None = None
    epilog: str | None = None

    @property
    def command_names(self) -> tuple[str, ...]:
        """The top-level commands `add_commands` adds."""
        return (self.name,)

    def configure(self, parser: argparse.ArgumentParser) -> None:
        """Add the group's arguments and subcommands to `parser`."""
        raise NotImplementedError

    def run(self, args: argparse.Namespace) -> int:
        """Run what was asked for and return the exit status."""
        raise NotImplementedError

    def parser_options(self) -> dict:
        return {"description": self.description, "epilog": self.epilog,
                "formatter_class": argparse.RawDescriptionHelpFormatter}

    def add_commands(self, commands) -> None:
        """Add this group to a command line's subparsers: one command, named `name`.

        Override to add several top-level commands; call ``set_defaults(group=self)`` on each.
        """
        parser = commands.add_parser(self.name, help=self.summary, **self.parser_options())
        self.configure(parser)
        parser.set_defaults(group=self)

    def run_command(self, command: str, argv: list[str] | None = None) -> int:
        """Run one of `command_names` as a program of its own. A group with several overrides this."""
        return self.main(argv)

    def main(self, argv: list[str] | None = None) -> int:
        """Run the group as a program of its own, called `name`."""
        parser = argparse.ArgumentParser(prog=self.name, **self.parser_options())
        self.configure(parser)
        return self.run(parser.parse_args(argv))


class CommandLine:
    """The command groups a project chose."""

    def __init__(self, groups: list[CommandGroup], *, prog: str | None = None, description: str | None = None):
        self.groups = {group.name: group for group in groups}
        if len(self.groups) != len(groups):
            raise ValueError("Two command groups have the same name")
        self.commands = {command: group for group in groups for command in group.command_names}
        if len(self.commands) != sum(len(group.command_names) for group in groups):
            raise ValueError("Two command groups add the same command")
        self.prog, self.description = prog, description

    def parser(self) -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(prog=self.prog, description=self.description)
        commands = parser.add_subparsers(dest="group_command", required=True)
        for group in self.groups.values():
            group.add_commands(commands)
        return parser

    def main(self, argv: list[str] | None = None) -> int:
        args = self.parser().parse_args(argv)
        group: CommandGroup = args.group
        return group.run(args)

    def run_group(self, name: str, argv: list[str] | None = None) -> int:
        """Run one command (a group, or one of a group's several) as a program of its own, for a script or task
        named after it."""
        return self.commands[name].run_command(name, argv)
