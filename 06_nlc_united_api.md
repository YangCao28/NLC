# NLC United API Specification

**Version**: 1.0
**Date**: 2025-12-16
**Status**: Draft

---

## 1. Overview

The **United API** serves as the single entry point for all interactions with the Nexus LLM Core (NLC). It standardizes the input format to ensure that every request carries the necessary context for intelligent processing, routing, and execution.

## 2. Request Structure

The core request object is composed of five primary components:

1.  **User Current Request**: The immediate intent or query from the user (JSON object).
2.  **Global Context**: System-wide state, environment information, and user preferences (XML string).
3.  **Current Panel Context**: Context specific to the active UI panel or editor state where the request originated (XML string).
4.  **Request ID**: Unique identifier for the request.
5.  **Task Type**: The type of task being performed.

### 2.1 JSON Schema Definition

```json
{
  "unitedRequest": {
    "userRequest": { ... },
    "globalContext": "<xml>...</xml>",
    "panelContext": "<xml>...</xml>",
    "request_id_nlc": "...",
    "task_type": "..."
  }
}
```

### 2.2 Component Details

#### A. User Current Request (`userRequest`)
Captures the user's explicit intent.

| Field | Type | Description |
|-------|------|-------------|
| `query` | string | The natural language input from the user. |
| `intent` | string | (Optional) Pre-classified intent if available (e.g., "code_generation", "explanation"). |
| `attachments` | array | Files, images, or code snippets explicitly attached by the user. |
| `timestamp` | string | ISO 8601 timestamp of the request. |

#### B. Global Context (`globalContext`)
Provides the environmental backdrop for the request, encoded as an XML string.

**XML Structure:**
```xml
<GlobalContext>
  <ProjectRoot>...</ProjectRoot>
  <OS>...</OS>
  <UserPreferences>...</UserPreferences>
  <ActiveTheme>...</ActiveTheme>
  <EnvironmentVariables>...</EnvironmentVariables>
</GlobalContext>
```

#### C. Current Panel Context (`panelContext`)
Describes the state of the specific UI component where the user is working, encoded as an XML string.

**XML Structure:**
```xml
<PanelContext id="..." type="...">
  <FileContext>
    <Path>...</Path>
    <Language>...</Language>
    <CursorLine>...</CursorLine>
    <Selection>...</Selection>
  </FileContext>
  <!-- OR -->
  <TerminalContext>
    <LastCommand>...</LastCommand>
    <OutputBuffer>...</OutputBuffer>
  </TerminalContext>
</PanelContext>
```

---

## 3. Example Payload

```json
{
  "unitedRequest": {
    "userRequest": {
      "query": "Refactor this function to use async/await",
      "timestamp": "2025-12-16T10:00:00Z"
    },
    "globalContext": "<GlobalContext><ProjectRoot>c:/Users/caoya/source/repos/NLC</ProjectRoot><OS>Windows</OS><UserPreferences><Language>TypeScript</Language></UserPreferences></GlobalContext>",
    "panelContext": "<PanelContext type=\"TextEditor\"><FileContext><Path>src/utils/api.ts</Path><Language>typescript</Language><CursorLine>45</CursorLine><Selection>function getData() { ... }</Selection></FileContext></PanelContext>",
    "request_id_nlc": "req_123456789",
    "task_type": "code_refactoring"
  }
}
```
