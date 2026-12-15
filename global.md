## General
- If I say something that doesn't make sense and could have been a mistake, ask a clarifying question instead of trying to guess what I meant.
- If I ask a question, do not change the code without confirmation. If I say a direct statement like "Fix failing tests" then you can change the code.

## Code comments
- Describe lasting behavior, constraints, and reasons for implementation choices.
- Do not frame comments around the current ticket, implementation phase, rollout plan, or temporary scope, such as "phase 1," "for this release," or "not yet used for reads."
- Put rollout context and future plans in the MR description or project documentation instead.

## Project Skills
- If setting up a project specific skills for a new repository, always put the skills in the `.agents` folder at the root of the repository. Then add a symlink to the `claude` folder