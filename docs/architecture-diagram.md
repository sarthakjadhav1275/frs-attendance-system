# FRS Architecture Diagram

```mermaid

flowchart TD

    subgraph Vision
        A[Camera] --> B[Face Detection]
        B --> C[Face Tracking]
        C --> D[Quality Assessment]
        D --> E[Liveness Detection]
        E --> F[Pose Estimation]
    end

    subgraph Processing
        F --> G[Embedding Extraction]
        G --> H[Matching]
        H --> I[Decision Engine]
        I --> J[Event Logging]
        J --> K[Attendance Tracking]
    end

    subgraph Storage
        L[Database] --> M[People Management]
        M --> N[Event History]
        N --> O[Attendance Records]
    end

    subgraph Interface
        P[Web UI] --> Q[Live View]
        Q --> R[People Management]
        R --> S[Attendance Table]
        S --> T[Event Log]
        T --> U[Settings]

        V[Mobile App] --> Q

        W[CLI] --> X[Enrollment]
        X --> Y[Identification]
        Y --> Z[Management]
    end

    subgraph Backend
        AA[FastAPI] --> AB[REST API]
        AB --> AC[WebSocket]
        AC --> AD[MJPEG Stream]
        AD --> AE[Authentication]
        AE --> AF[Authorization]
        AF --> AG[Runner Thread]
        AG --> AH[Pipeline Execution]
    end

    Vision --> Processing
    Processing --> Storage
    Storage --> Interface
    Interface --> Backend
    Backend --> Vision

```

## Key Components

1. **Vision Pipeline**
   - Face detection, tracking, quality assessment, liveness detection, pose estimation

2. **Processing Pipeline**
   - Embedding extraction, matching, decision engine, event logging, attendance tracking

3. **Storage Layer**
   - Database, people management, event history, attendance records

4. **Interface Layer**
   - Web UI (live view, people management, attendance table, event log, settings)
   - Mobile App (mirrors web UI)
   - CLI (enrollment, identification, management)

5. **Backend System**
   - FastAPI with REST API, WebSocket, MJPEG stream, authentication, authorization, runner thread, pipeline execution

## Data Flow

1. **Input**: Camera feed or CLI commands
2. **Processing**: Vision pipeline and processing pipeline
3. **Storage**: Database updates
4. **Output**: UI updates, event logs, attendance records

## Technology Stack

- **Frontend**: React, TypeScript, Vite
- **Backend**: FastAPI, Python, SQLite
- **Vision**: OpenCV, ONNX Runtime, InsightFace
- **Deployment**: Docker, Kubernetes (future)

## Security Considerations

- **Authentication**: Admin authentication for all endpoints
- **Authorization**: Role-based access control
- **Data Protection**: Encrypted database, secure storage of face data
- **Audit Logging**: Comprehensive event and audit logs

## Future Enhancements

- **Multi-camera support**: Scalable architecture for multiple cameras
- **Mobile integration**: Enhanced mobile app features
- **Cloud deployment**: Cloud-based processing and storage

## Diagram Notes

- The diagram shows the main components and their interactions
- Arrows indicate the flow of data and control
- Subgraphs group related components for clarity
- The backend is central to the system, connecting all other components

This architecture diagram provides a high-level overview of the FRS system, showing how the various components interact and how data flows through the system.