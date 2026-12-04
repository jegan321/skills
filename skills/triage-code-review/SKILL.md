---
name: triage-code-review
description: 'Triage code review feedback'
metadata:
  original-author: "John Egan"
---

# Triage Code Review

Start with a merge request or user-provided code review feedback. If no merge request or comments are provided, check if GitLab has an open MR for the current branch. Else, prompt the user for the MR URL or the Jira ticket number. Only review GitLab comments that are not resolved.

## Analyze

Analyze each comment. Do not assume the reviewer has more context than you. If more context is needed, ask the user. Be extra skeptical of automated code reviewers such as CodeRabbit.

## Review Only

Do not change any code unless the user says so. The first step is to respond to the feedback and make a decision.

## Output

Produce a clean, simple UI that lists the comments along with your analysis. Each comment should include:
- Author - CodeRabbit or the peson who wrote of the comment. Say User if the comment came from the prompt.
- Timestamp - An exact timestamp along with a description like "About 1 hour ago" or "About 2 days ago"
- Short description - About 5-20 words, can re-use the CodeRabbit one or make a new one.
- Comment - The verbatim comment content
- Severity - This is your assessment of the severity, not CodeRabbit's. Options are CRITICAL, MAJOR, MINOR, NIT PICK, FALSE POSITIVE and ALREADY FIXED.
- Advice - Your suggestion for how to handle this issue. Could be a code fix or something like "this is such an unlikely edge case that is is not worth making a code change at this time"
- Prompt - The prompt to pass to a coding agent to fix it. Can re-use the CodeRabbit one.
