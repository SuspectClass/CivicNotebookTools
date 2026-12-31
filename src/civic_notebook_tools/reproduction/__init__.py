"""Check that a published run can be reproduced, and publish one with the checks that make sure of it.

A project takes the commands as `commands.ReproductionCommands`, given its
`storage.publishing_project.PublishingProject` (whose `run_report` and `clean_report` it implements) and, as
`adapter_class`, its snapshot adapter. `compare`, `reproduce` and `publish_cli` hold what the commands do.
"""
