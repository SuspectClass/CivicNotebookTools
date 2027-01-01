"""Run a project's reports outside Jupyter, and delete what they wrote.

`runner.Runner` runs a report as a sealed run into its exports folder, `commands.RunCommands` is the `execute`
and `clean-exports` commands, and `publishing.RunnerPublishingProject` is the publishing project whose
`run_report` uses the runner. Change any of them by subclassing.
"""
