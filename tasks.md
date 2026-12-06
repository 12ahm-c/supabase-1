# Task: Transform the Existing Application into a Fully Functional AI Computer Assistant

You are acting as a Senior Software Engineer, AI Agent Architect, and Full-Stack Developer.

Your task is to extend the existing application by implementing three core capabilities that work together through a single intelligent conversational interface.

**IMPORTANT: This is an existing project with an existing prototype. Do not rebuild it from scratch. Do not replace its architecture or technologies without a compelling technical reason. First understand the existing codebase, then implement the required capabilities within its current architecture.**

## 1. Product Vision

Transform the application into a personal AI Computer Assistant that lives inside the user's computer through a companion agent installed on that computer and controlled through the existing web application.

The user should be able to communicate naturally with their computer, ask questions, explore their files and projects, understand system problems, and request actions to be executed locally.

The assistant must not be a simple chatbot that only generates text.

It must understand the actual state of the computer, access authorized local resources, and perform real operations through the companion agent.

All three capabilities must be accessible through ONE conversational interface.

## 2. Core Capability One: Computer Understanding and Diagnostics

The assistant must understand the actual state of the connected computer.

### Required functionality

Collect and expose relevant system information, including:

- CPU usage and performance.
- RAM usage and available memory.
- Disk usage and available storage.
- Battery status when available.
- Temperature and hardware sensors when supported.
- Running processes and their resource consumption.
- Installed applications.
- Startup applications and services.
- System uptime.
- Relevant system errors and logs.
- Network connectivity and basic network diagnostics.
- Operating system information.

Implement continuous or periodic monitoring using an efficient approach that does not unnecessarily consume system resources.

### Intelligent diagnosis

The assistant must be able to:

- Answer questions about the current computer state.
- Identify abnormal resource consumption.
- Explain system errors in understandable language.
- Identify suspicious or unusual behavior based on observable evidence.
- Analyze relationships between multiple system symptoms.
- Provide troubleshooting recommendations.
- Distinguish confirmed facts from probable causes.
- Explain its findings using actual measurements and collected evidence.

Never invent system information or claim that a problem exists without supporting evidence.

If information is unavailable, explicitly communicate that limitation.

## 3. Core Capability Two: File and Project Exploration

The assistant must be able to explore files and development projects on the user's computer.

### Local, on-demand file access

The user has authorized searches across their files. Do not show a separate file-management page or require a folder picker. File access is performed only by the companion agent on the user's computer when the user asks for it in the chat. Search on demand; do not build or persist a file index.

The agent must search locally and return bounded metadata and relevant, redacted excerpts through the backend to the same chat response. Do not store file contents, excerpts, or paths in the application database. Keep search requests/results transient in memory and discard them after the response/action window expires. Exclude operating-system and generated dependency/build trees for performance; never send credentials, private keys, or secrets to an AI provider.

Implement local search that supports:

- Finding files by name.
- Searching file contents.
- Searching by file extension and type.
- Finding folders and project directories.
- Identifying project structures.
- Finding relevant configuration files.
- Discovering source code files.
- Searching for functions, classes, variables, and code references.
- Identifying relationships between project components.

### Project understanding

The assistant should understand common project structures, including:

- Python projects.
- JavaScript and TypeScript projects.
- React and Next.js projects.
- Flutter and Dart projects.
- Node.js projects.
- Other common development environments where practical.

It should answer questions such as:

- Where is the database configuration file?
- Where is the login function implemented?
- Explain this project's folder structure.
- Find all files related to authentication.
- Where is this function defined?
- Which files are responsible for API communication?
- Find configuration files in this project.
- Explain the relationship between these components.

### File interaction

The assistant should be able to:

- Show the exact file path.
- Display relevant file information.
- Open a file or its containing folder.
- Open a project in its associated editor when available.
- Present search results with useful context.

Present matching paths and brief context inline in the conversation. Do not create a separate file explorer page.

Important security requirements:

- Access the user's files only to answer a request made in the conversation.
- Never expose passwords, private keys, API tokens, or other secrets to the AI model.
- Do not read sensitive file contents into the model; redact likely secret values from excerpts.
- Apply appropriate size limits and file type restrictions.
- Do not modify or delete files without explicit user approval.

## 4. Core Capability Three: Executing Tasks on the Computer

The assistant must be able to execute real tasks on the connected computer through the companion agent.

This capability transforms the assistant from an informational tool into an actionable computer assistant.

### Supported tasks

Implement a controlled action system that supports operations such as:

**File management**
- Create folders.
- Rename files.
- Move files.
- Copy files.
- Organize files by type.
- Open files and folders.
- Generate reports.

**Application management**
- Launch applications.
- Open development environments.
- Open specific projects.
- Open files in their associated applications.
- Retrieve application information.

**Development assistance**
- Open a project in VS Code or another installed editor.
- Locate and open specific source files.
- Run approved project commands.
- Execute tests.
- Collect and explain execution errors.
- Help users navigate their development projects.

**System assistance**
- Run approved diagnostic operations.
- Perform safe system maintenance tasks.
- Execute predefined troubleshooting procedures.

### Action execution architecture

Never allow the AI model to execute arbitrary shell commands directly.

Implement a secure action execution layer:

1. The AI interprets the user's request.
2. It converts the request into a structured action.
3. The backend validates the action and permissions.
4. The user is asked for approval when required.
5. The backend sends the authorized action to the correct companion agent.
6. The companion agent validates and executes the operation locally.
7. The companion agent returns the actual result.
8. The AI explains the outcome to the user.

Implement:

- An allowlist of supported operations.
- Strict input validation.
- Permission checks.
- Execution timeouts.
- Action logs.
- Error handling.
- Duplicate execution protection.
- Clear success and failure reporting.
- Cancellation where technically possible.

Destructive or security-sensitive actions must require explicit confirmation.

Never claim an operation succeeded unless the companion agent confirms its actual result.

## 5. Unified Conversational AI Interface

All three capabilities must operate through one conversational interface.

The user should not need to understand which internal subsystem handles a request.

Examples:

User: "Why is my computer slow?"

Assistant:
- Retrieves actual system metrics.
- Analyzes the evidence.
- Identifies potential causes.
- Presents a clear explanation.
- Suggests appropriate actions.

User: "Find the database configuration file in my project."

Assistant:
- Searches authorized project directories.
- Identifies relevant files.
- Displays their paths.
- Offers to open the selected file.

User: "Open my project in VS Code."

Assistant:
- Identifies the requested project.
- Checks whether VS Code is available.
- Requests approval if necessary.
- Executes the action locally.
- Reports the actual result.

### AI orchestration

Implement an intelligent intent-routing mechanism that distinguishes between:

- Computer diagnostics.
- System information requests.
- File searches.
- Project exploration.
- Application launching.
- File operations.
- Computer actions.
- General technical questions.

Use tools/functions for real operations instead of asking the language model to fabricate results.

The AI must be context-aware and retain relevant conversation context without exposing sensitive local data unnecessarily.

## 6. Companion Agent Integration

The companion agent is a critical component of the product.

Inspect its existing implementation and extend it rather than creating a second competing agent.

It must:

- Maintain a secure connection with the backend.
- Identify its associated computer.
- Send system telemetry.
- Receive authorized tasks.
- Execute supported local operations.
- Return execution results.
- Handle disconnections and reconnections.
- Resume synchronization when connectivity returns.
- Operate efficiently in the background.

The web application must never pretend it can access local computer files directly without the companion agent.

## 7. Unified User Experience

Create a coherent interface that makes the user feel they are talking to an intelligent assistant living inside their computer.

The main interaction should be conversational.

Depending on the request, the assistant should be able to display:

- Diagnostic cards.
- System metrics.
- Interactive file search results.
- Project structure trees.
- File paths.
- Action confirmation dialogs.
- Execution progress.
- Execution results.
- Before-and-after measurements.

Do not turn the application into a collection of disconnected dashboards.

Keep the existing visual identity and improve it consistently.

## 8. Security and Privacy

Security is a fundamental requirement.

Implement:

- Authenticated computer-agent communication.
- Secure transport.
- Device ownership verification.
- Directory authorization.
- Least-privilege access.
- Secret and credential redaction.
- Explicit approval for sensitive operations.
- Safe command execution.
- Audit logs.
- Protection against unauthorized remote actions.

The AI model must never have unrestricted access to the user's computer.

## 9. Implementation Methodology

Follow this development process:

### Phase 1: Inspect the existing project

Before changing anything:

- Inspect the entire repository structure.
- Read the existing requirements and architecture documentation.
- Identify frontend, backend, database, AI integration, and companion agent.
- Understand the current communication protocol.
- Identify existing reusable components and services.
- Identify incomplete or simulated functionality.
- Identify architectural limitations.

Do not assume the project uses any technology without verifying the actual source code.

### Phase 2: Create an implementation plan

Document:

- Existing architecture.
- Required modifications.
- New modules and services.
- API changes.
- Database changes.
- Agent capabilities.
- Security requirements.
- Dependencies.
- Implementation sequence.

Avoid unnecessary dependencies and duplicated functionality.

### Phase 3: Implement the features

Implement all three core capabilities and connect them to the unified conversational interface.

Work incrementally while preserving existing working functionality.

### Phase 4: Test real functionality

Test each capability on a real connected computer.

Verify that:

- System metrics are accurate.
- File searches return actual local results.
- Project exploration works on real repositories.
- Application launching works.
- File operations execute correctly.
- Approval mechanisms work.
- Agent disconnections are handled.
- Errors are reported accurately.
- Unauthorized operations are rejected.

Do not use mock data to claim that a feature works.

Mocks may only be used for isolated development tests and must not be presented as real functionality.

### Phase 5: Final verification

Provide a clear report containing:

1. Features successfully implemented.
2. Features partially implemented.
3. Features not implemented and why.
4. New and modified files.
5. Database and API changes.
6. Security measures implemented.
7. Tests performed and their results.
8. Any remaining limitations.

## 10. Critical Instructions

- Preserve the existing prototype and its architecture.
- Do not rebuild the application from scratch.
- Do not remove existing working functionality.
- Do not create decorative features that have no working backend.
- Do not simulate computer access.
- Do not fabricate AI capabilities.
- Do not expose unrestricted shell execution.
- Do not stop after writing an implementation plan.
- Proceed with actual implementation after inspecting the project.
- If something is technically impossible with the current architecture, explain why and implement the best safe alternative.

**Final objective:**

Deliver a working AI Computer Assistant that allows users to understand their computer, explore their authorized files and projects, and execute real tasks on their computer through one intelligent conversational interface.
