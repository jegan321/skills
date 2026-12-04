---
name: jira
description: Interact with Jira
metadata:
  original-author: "John Egan"
---

# Jira

Use `acli` to send requests to Jira. If auth is missing, tell the user to authenticate and wait. Then, continue with the request. 

## Updates

Most of your requests will be readonly. Do not make any updates to Jira without confirming first, unless the operation is listed here:
- Change the status of a Jira ticket
- Add a comment to a ticket
