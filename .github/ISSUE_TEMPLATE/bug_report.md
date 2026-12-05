name: Bug Report
description: Report a reproducible bug in IntelliBid
title: "[Bug]: "
labels: ["bug"]
body:
  - type: markdown
    attributes:
      value: |
        Thank you for reporting an issue! **Never attach confidential contractor bids or sensitive government procurement documents.**
  - type: textarea
    id: description
    attributes:
      label: Description
      description: Clear description of what went wrong.
    validations:
      required: true
  - type: textarea
    id: steps
    attributes:
      label: Steps to Reproduce
      placeholder: |
        1. Upload tender file ...
        2. Trigger evaluation ...
    validations:
      required: true
  - type: textarea
    id: expected
    attributes:
      label: Expected vs. Actual Behavior
    validations:
      required: true
  - type: textarea
    id: environment
    attributes:
      label: Environment
      placeholder: |
        - OS: Windows 11 / Ubuntu 24.04
        - Python: 3.13
        - Ollama model: qwen3:4b
  - type: textarea
    id: logs
    attributes:
      label: Sanitized Logs
      description: Paste only non-sensitive stack traces or terminal output.
