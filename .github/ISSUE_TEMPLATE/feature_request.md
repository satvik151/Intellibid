name: Feature Request
description: Propose an enhancement or new capability for IntelliBid
title: "[Feature]: "
labels: ["enhancement"]
body:
  - type: textarea
    id: problem
    attributes:
      label: Problem Statement
      description: What procurement or engineering bottleneck does this solve?
    validations:
      required: true
  - type: textarea
    id: proposal
    attributes:
      label: Proposed Improvement
    validations:
      required: true
  - type: textarea
    id: use_case
    attributes:
      label: Procurement Use Case & Alternatives
      description: Describe how an evaluator would use this and any alternatives considered.
