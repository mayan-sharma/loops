from deskq.cli.commands import assignments, comments, maintenance, reports, tickets, users

COMMAND_MODULES = [tickets, comments, assignments, users, reports, maintenance]

__all__ = ["COMMAND_MODULES"]
