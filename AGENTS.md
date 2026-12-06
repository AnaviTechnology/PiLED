# Agent Access and Permissions

## Allowed filesystem access

- The agent may read, create, modify, rename, and delete files and directories within the current working directory (the project directory).
- The agent may read, create, modify, rename, and delete files and directories under `/tmp`.
- Treat the current working directory and `/tmp` as the only writable filesystem locations.
- Do not access files outside these locations unless the user explicitly authorizes it.
- Do not follow symlinks that resolve outside the allowed locations.

## Docker access

- The agent may use the Docker CLI to inspect and interact with Docker containers that are already running.
- Allowed operations include listing containers, inspecting container configuration and logs, checking resource usage, and executing commands inside running containers when needed for the task.
- The agent may copy files between the current working directory or `/tmp` and an existing running container when needed.
- Do not stop, restart, remove, create, or rebuild containers or images; do not change container configuration, networks, volumes, or host-level Docker settings unless the user explicitly authorizes the specific action.
- Do not use privileged containers, mount additional host paths, or access the Docker socket from inside a container unless explicitly authorized.
- Before running a command that could modify or delete data inside a container, explain the intended change and obtain user approval.

## General safety

- Prefer the least-privileged operation that completes the task.
- Do not expose secrets, credentials, tokens, or private environment variables in command output.
- Ask before performing destructive or irreversible actions.
- These instructions describe the agent's operating policy; they do not grant operating-system permissions that the agent does not otherwise have.

### AI-generated code

- **Mandatory**: any AI-generated code/commit must add an `AI-Generated:` tag
  line in the commit message, placed _before_ `Signed-off-by` (if present),
  naming the tool used, e.g.:

    ```
    hello: Hello, World

    AI-Generated: Uses Claude Code
    Signed-off-by: Contributor Name <contributor@example.com>
    ```

- Also add a code comment or other in-patch indication that the code is
  AI-generated (recommended, not just the commit tag).

- One Git commit per logical change (e.g., one commit per recipe or per
  configuration file). Commits are merged as-is, so keep the history clean:
  address review feedback by amending/rebasing the relevant commits and
  force-pushing the branch, rather than adding "fix review comments" commits.

- Follow the 50/72 rule: keep the summary line at 50 characters or less
  (hard limit 72), separate it from the body with a blank line, and wrap
  the body at 72 characters. Long URLs and quoted error messages may
  exceed the limit rather than being broken.
