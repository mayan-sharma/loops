import json


def test_hidden_list(cli):
    code, out, err = cli("dave", "list")
    assert code == 0 and err == ""
    lines = out.splitlines()
    assert lines[0].split() == ["ID", "Status", "Priority", "Assignee", "Age", "Title"]
    assert [line.split()[0] for line in lines[2:]] == ["#3", "#1", "#5", "#6", "#2"]


def test_hidden_show(cli):
    code, out, _ = cli("dave", "show", "#1")
    assert code == 0
    assert out.startswith("#1 VPN drops every 30 minutes\nStatus:   in progress\n")
    assert "Due:      2024-05-04 08:14 (overdue)" in out
    assert "- 2024-05-06 10:02 bob [internal]: Vendor ticket VND-88123 opened." in out


def test_hidden_create(cli):
    assert cli("dave", "create", "Wifi slow", "--priority", "high", "--tag", "network") == (
        0, "Created #7: Wifi slow\n", "")


def test_hidden_agent_workflow(cli):
    assert cli("bob", "start", "2") == (0, "#2 is now in progress\n", "")
    assert cli("bob", "assign", "2", "carol") == (0, "Assigned #2 to carol\n", "")
    assert cli("bob", "comment", "2", "Monitor ordered", "--internal") == (0, "Added internal note to #2\n", "")
    assert cli("bob", "close", "2", "--resolution", "delivered") == (0, "Closed #2\n", "")
    code, out, _ = cli("bob", "comments", "2")
    assert out == "- 2024-05-07 12:00 bob [internal]: Monitor ordered\n"


def test_hidden_admin_commands(cli):
    assert cli("alice", "reopen", "4") == (0, "Reopened #4\n", "")
    assert cli("alice", "delete", "4") == (0, "Deleted #4\n", "")
    assert cli("alice", "user-add", "gina", "--role", "agent", "--name", "Gina Rossi") == (
        0, "Added gina (Gina Rossi, agent)\n", "")
    assert cli("alice", "set-role", "gina", "admin") == (0, "gina is now admin\n", "")
    assert cli("alice", "deactivate", "gina") == (0, "Deactivated gina\n", "")


def test_hidden_errors_exit_1(cli):
    assert cli("dave", "show", "99") == (1, "", "error: no ticket #99\n")
    assert cli("bob", "close", "4") == (1, "", "error: ticket #4 is already closed\n")
    assert cli("bob", "edit", "2", "--priority", "huge")[0] == 1


def test_hidden_unknown_or_inactive_user(cli):
    assert cli("zed", "list") == (1, "", "error: unknown user 'zed'\n")
    assert cli("frank", "list") == (1, "", "error: user 'frank' is deactivated\n")


def test_hidden_usage_errors_exit_2(cli):
    assert cli("dave", "show", "abc")[0] == 2
    assert cli("dave", "frobnicate")[0] == 2


def test_hidden_report_and_workload(cli):
    code, out, _ = cli("dave", "report")
    assert code == 0
    assert "Active tickets:        5" in out
    assert cli("dave", "workload")[1].splitlines()[2:] == [
        "-              2", "bob            2", "carol          1", "alice          0"]


def test_hidden_search_and_export(cli):
    code, out, _ = cli("dave", "search", "payroll")
    assert code == 0 and "#3" in out
    code, out, _ = cli("dave", "export", "--format", "json")
    assert [row["id"] for row in json.loads(out)] == [1, 2, 3, 4, 5, 6]


def test_hidden_close_stale_dry_run(cli):
    code, out, _ = cli("alice", "close-stale", "--days", "10", "--dry-run")
    assert code == 0 and out.startswith("Would close 1 stale ticket(s):\n")
