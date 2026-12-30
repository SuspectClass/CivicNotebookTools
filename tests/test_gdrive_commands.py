"""How a project takes Google Drive: registration on import, the sign-in commands and the setup help."""
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from civic_notebook_tools import gdrive
from civic_notebook_tools.commands.command_line import CommandLine
from civic_notebook_tools.commands.describe import describe
from civic_notebook_tools.gdrive import gdrive_google
from civic_notebook_tools.gdrive.commands import GoogleDriveCommands
from civic_notebook_tools.storage.base import StorageAuthError
from civic_notebook_tools.storage.publishing_project import PublishingProject
from storage_project import PROJECT, REPOSITORY

EXPECTED = Path(__file__).parent / "expected_output" / "gdrive_commands.txt"


@pytest.fixture(autouse=True)
def restore_help_repository(monkeypatch):
    monkeypatch.setattr(gdrive.gdrive, "help_repository", "")


def command_line():
    return CommandLine([GoogleDriveCommands(PROJECT)], prog="tool")


@pytest.fixture
def google(monkeypatch, tmp_path):
    """Stands in for signing in and for the saved token, so nothing reaches Google."""
    calls = []
    monkeypatch.setattr(gdrive_google, "login", lambda scopes: calls.append(scopes) or tmp_path / "token.json")
    monkeypatch.setattr(gdrive_google, "credentials", lambda: SimpleNamespace(token="ya29.test"))
    return calls


def test_the_sign_in_commands_and_options_are_the_expected_ones():
    assert describe(command_line().parser(), "tool") == EXPECTED.read_text()


def test_both_commands_run_from_a_command_line_and_the_login_group_on_its_own(google, capsys):
    assert command_line().main(["gdrive-login"]) == 0
    assert command_line().main(["gdrive-login", "--write"]) == 0
    assert google == [gdrive_google.READ_SCOPES, gdrive_google.WRITE_SCOPES]
    assert "read and write access to Drive." in capsys.readouterr().out
    assert command_line().main(["gdrive-token"]) == 0
    assert command_line().run_group("gdrive-login", ["--print-token"]) == 0
    assert capsys.readouterr().out == "ya29.test\n" * 2


def test_a_group_run_on_its_own_is_named_gdrive_login(capsys):
    with pytest.raises(SystemExit):
        command_line().run_group("gdrive-login", ["--help"])
    assert capsys.readouterr().out.startswith("usage: gdrive-login [-h] [--write] [--print-token]")


def test_a_failed_sign_in_is_reported_without_a_traceback(monkeypatch, capsys):
    def refuse(scopes):
        raise StorageAuthError("No Google OAuth client")

    monkeypatch.setattr(gdrive_google, "login", refuse)
    assert command_line().main(["gdrive-login"]) == 2
    assert capsys.readouterr().err == "error: No Google OAuth client\n"


def test_the_setup_help_links_to_the_readme_of_the_projects_repository(monkeypatch):
    assert "github.com" not in gdrive_google.setup_help()
    assert gdrive_google.setup_help().endswith("download its JSON.")
    gdrive.enable(PROJECT)
    link = f"https://github.com/{REPOSITORY}#google-drive"
    assert gdrive_google.setup_help().endswith(f"download its JSON. Details: {link}")
    monkeypatch.setitem(sys.modules, "googleapiclient", None)  # an import of None raises ImportError
    with pytest.raises(StorageAuthError) as error:
        gdrive_google._libraries()
    assert str(error.value) == ("Google Drive needs the optional libraries: run `poetry install --with storage`. "
                                f"Setup steps: {link}")


def test_without_a_repository_the_missing_libraries_message_has_no_link(monkeypatch):
    gdrive.enable(PublishingProject())
    monkeypatch.setitem(sys.modules, "googleapiclient", None)
    with pytest.raises(StorageAuthError) as error:
        gdrive_google._libraries()
    assert str(error.value) == "Google Drive needs the optional libraries: run `poetry install --with storage`."


@pytest.mark.parametrize("setting, expected", [(None, "~/.config/notebook-project"), ("/elsewhere", "/elsewhere")])
def test_the_sign_in_folder_is_shared_unless_the_environment_names_another(setting, expected):
    import os

    environment = {key: value for key, value in os.environ.items() if key != "NOTEBOOK_PROJECT_CONFIG_DIR"}
    if setting:
        environment["NOTEBOOK_PROJECT_CONFIG_DIR"] = setting
    check = "from civic_notebook_tools.gdrive import gdrive_google as g; print(g.CONFIG_DIR)"
    done = subprocess.run([sys.executable, "-c", check], capture_output=True, text=True, env=environment, check=True)
    assert done.stdout.strip() == str(Path(expected).expanduser())


def test_importing_the_module_alone_registers_drive_and_needs_no_google_library():
    """In a process of its own, so that nothing another test imported can have registered Drive for it."""
    check = """
import sys
from civic_notebook_tools.storage import links, locations
import civic_notebook_tools.gdrive as gdrive
for url in ("gdrive:abc", "https://drive.google.com/drive/folders/abc"):
    backend, ref = locations._backend(url)
    print(backend.__name__, ref)
print(links.folder_link(gdrive.GDriveStorage(None, "abc")))
print(sorted(name for name in sys.modules if name.split(".")[0] in ("googleapiclient", "google_auth_oauthlib")))
"""
    done = subprocess.run([sys.executable, "-c", check], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == ["civic_notebook_tools.gdrive.gdrive abc"] * 2 + [
        "https://drive.google.com/drive/folders/abc", "[]"]


def test_the_sign_in_module_still_runs_as_a_program():
    done = subprocess.run([sys.executable, "-m", "civic_notebook_tools.gdrive.gdrive_google", "--help"],
                          capture_output=True, text=True)
    assert done.returncode == 0 and done.stdout.startswith("usage: gdrive-login") and done.stderr == ""
