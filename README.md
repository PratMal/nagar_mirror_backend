# NagarMirror Backend API Documentation

> **Version:** 1.0.0  
> **Base URL:** `http://localhost:8000`  
> **Last Updated:** March 2026

---

## 📋 Table of Contents

1. [Overview](#overview)
2. [Authentication](#authentication)
3. [API Endpoints](#api-endpoints)
   - [Health Check](#1-health-check)
   - [Auth Router](#2-auth-router)
   - [Complaints Router](#3-complaints-router)
   - [Twin Router](#4-twin-router)
   - [Infrastructure Router](#5-infrastructure-router)
   - [Trust Router](#6-trust-router)
   - [Voice Router](#7-voice-router)
   - [Grief Router](#8-grief-router)
   - [Clusters Router](#9-clusters-router)
   - [Strike List Router](#10-strike-list-router)
   - [Chat Router](#11-chat-router)
   - [Jobs Router](#12-jobs-router)
   - [Seed Status Router](#13-seed-status-router)
4. [WebSocket API](#websocket-api)
5. [Background Jobs](#background-jobs)
6. [Data Models](#data-models)
7. [Error Codes](#error-codes)
8. [Rate Limits & Best Practices](#rate-limits--best-practices)

---

## Overview

NagarMirror is a **Citizen Intelligence Platform** for Indian Municipal Corporations. The backend provides APIs for:

- **Citizen complaint management** with AI-powered classification
- **Grief Score tracking** — quantifying citizen suffering from unresolved issues
- **Trust Ledger** — tamper-evident accountability chain
- **Digital Twin** — real-time infrastructure health monitoring
- **Predictive analytics** — cascade failure prediction using graph analysis

### Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        Frontend (React/Next.js)                  │
└─────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────┐
│                     FastAPI Backend (Python)                     │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────────┐  │
│  │   Routers   │  │  Services   │  │    ML Modules           │  │
│  │  (13 total) │  │  (business  │  │  - Gemini AI            │  │
│  │             │  │   logic)    │  │  - Complaint Classifier │  │
│  │             │  │             │  │  - DNA Clusterer        │  │
│  └─────────────┘  └─────────────┘  └─────────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
         │                  │                    │
         ▼                  ▼                    ▼
┌─────────────┐    ┌─────────────┐      ┌─────────────┐
│ PostgreSQL  │    │    Redis    │      │   Neo4j     │
│ (Supabase)  │    │   (Cache)   │      │  (Graph DB) │
│             │    │             │      │             │
│ - Users     │    │ - Sessions  │      │ - Infra     │
│ - Complaints│    │ - Grief     │      │   nodes     │
│ - Trust     │    │   scores    │      │ - AFFECTS   │
│   Ledger    │    │ - Alerts    │      │   edges     │
└─────────────┘    └─────────────┘      └─────────────┘
```

### Key Concepts

| Concept | Description |
|---------|-------------|
| **Grief Score** | Quantifies citizen suffering: `f(days_open, severity, type, population)`. Compounds non-linearly over time like debt. |
| **Trust Ledger** | SHA-256 hash chain recording every action (file, resolve, confirm, dispute) for tamper-evident accountability. |
| **Digital Twin** | Real-time graph model of city infrastructure with health scores and cascade predictions. |
| **DNA Clustering** | Groups related complaints by location, type, and time using DBSCAN algorithm. |
| **Moral Alert** | Triggered when a complaint's Grief Score exceeds threshold (50.0), demanding officer attention. |

---

## Authentication

### JWT Bearer Token

All protected endpoints require a JWT token in the `Authorization` header:

```
Authorization: Bearer <token>
```

### Token Structure

```json
{
  "sub": "user_id_here",
  "role": "citizen|officer|supervisor",
  "exp": 1234567890
}
```

### Role-Based Access

| Role | Permissions |
|------|-------------|
| `citizen` | File complaints, view own complaints, confirm/dispute resolutions |
| `officer` | All citizen permissions + resolve complaints, view briefs, alerts, clusters, strike list, chat, jobs |
| `supervisor` | All officer permissions + administrative functions |

### Obtaining a Token

```bash
# 1. Register a user
curl -X POST http://localhost:8000/api/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "email": "user@example.com",
    "password": "securepass123",
    "name": "John Doe",
    "role": "citizen",
    "ward_id": "W7"
  }'

# 2. Login to get token
curl -X POST http://localhost:8000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "email": "user@example.com",
    "password": "securepass123"
  }'

# Response:
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "token_type": "bearer",
  "user_id": "abc123",
  "role": "citizen",
  "name": "John Doe"
}
```

---

## API Endpoints

### Endpoint Summary

| Router | Prefix | Endpoints | Auth Required |
|--------|--------|-----------|---------------|
| Health | `/health` | 1 | ❌ |
| Auth | `/api/auth` | 3 | Partial |
| Complaints | `/api/complaints` | 5 | ✅ |
| Twin | `/api/twin` | 4 | ✅ |
| Infrastructure | `/api/infrastructure` | 7 | ❌ |
| Trust | `/api/trust` | 4 | Partial |
| Voice | `/api/voice` | 1 | ❌ |
| Grief | `/api/grief` | 5 | Partial |
| Clusters | `/api/clusters` | 3 | ✅ Officer |
| Strike List | `/api/strikelist` | 2 | ✅ Officer |
| Chat | `/api/chat` | 1 | ✅ Officer |
| Jobs | `/api/jobs` | 2 | ✅ Officer |
| Seed Status | `/api/seed` | 1 | ❌ |

**Total: 39 endpoints**

---

### 1. Health Check

Basic health check endpoint for monitoring and load balancers.

#### `GET /health`

**Authentication:** None

**Response:**
```json
{
  "status": "ok",
  "service": "NagarMirror API",
  "version": "1.0.0",
  "timestamp": "2026-03-27T06:00:00Z"
}
```

---

### 2. Auth Router

**Prefix:** `/api/auth`

Handles user registration, login, and profile retrieval.

#### `POST /api/auth/register`

Register a new user account.

**Authentication:** None

**Request Body:**
```json
{
  "email": "citizen@example.com",
  "password": "password123",
  "name": "Priya Sharma",
  "role": "citizen",
  "ward_id": "W7",
  "phone": "+91-9876543210"
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `email` | string | ✅ | Valid email address |
| `password` | string | ✅ | Min 6 characters |
| `name` | string | ✅ | 2-100 characters |
| `role` | enum | ❌ | `citizen` (default), `officer`, `supervisor` |
| `ward_id` | string | ❌ | Ward identifier (e.g., "W7") |
| `phone` | string | ❌ | Phone number |
| `department` | string | ❌ | For officers only |

**Response (201 Created):**
```json
{
  "user_id": "usr_abc123",
  "name": "Priya Sharma",
  "email": "citizen@example.com",
  "role": "citizen",
  "ward_id": "W7",
  "is_active": true
}
```

---

#### `POST /api/auth/login`

Authenticate and receive JWT token.

**Authentication:** None

**Request Body:**
```json
{
  "email": "citizen@example.com",
  "password": "password123"
}
```

**Response (200 OK):**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer",
  "user_id": "usr_abc123",
  "role": "citizen",
  "name": "Priya Sharma"
}
```

**Error (401 Unauthorized):**
```json
{
  "detail": "Invalid email or password"
}
```

---

#### `GET /api/auth/me`

Get current user's profile.

**Authentication:** ✅ Required (any role)

**Response (200 OK):**
```json
{
  "user_id": "usr_abc123",
  "name": "Priya Sharma",
  "email": "citizen@example.com",
  "role": "citizen",
  "ward_id": "W7",
  "phone": "+91-9876543210",
  "prevention_credits": 12.5,
  "is_active": true
}
```

---

### 3. Complaints Router

**Prefix:** `/api/complaints`

Complete complaint lifecycle management.

#### `POST /api/complaints`

File a new complaint.

**Authentication:** ✅ Required (citizen only)

**Request Body:**
```json
{
  "description": "Large pothole on MG Road near Karol Bagh metro causing accidents",
  "complaint_type": "Roads & Infrastructure",
  "severity": 4,
  "lat": 28.6519,
  "lng": 77.1909,
  "ward_id": "W7",
  "photo_url": "https://storage.example.com/photo123.jpg",
  "voice_recording_url": null
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `description` | string | ✅ | Detailed complaint description |
| `complaint_type` | string | ✅ | Category (see list below) |
| `severity` | int | ✅ | 1-5 scale (5 = critical) |
| `lat` | float | ✅ | Latitude (-90 to 90) |
| `lng` | float | ✅ | Longitude (-180 to 180) |
| `ward_id` | string | ✅ | Ward identifier |
| `photo_url` | string | ❌ | URL to uploaded photo |
| `voice_recording_url` | string | ❌ | URL to voice recording |

**Valid Complaint Types:**
- `Roads & Infrastructure`
- `Water & Drainage`
- `Solid Waste & Sanitation`
- `Electricity & Utilities`
- `Public Health & Environment`
- `Encroachment & Planning`
- `Public Safety & Emergency`
- `Civic Services & Administration`

**Response (201 Created):**
```json
{
  "complaint_id": "CMP-2026-03-27-A1B2C3",
  "status": "filed",
  "message": "Complaint filed successfully",
  "tracking_url": "/api/complaints/CMP-2026-03-27-A1B2C3"
}
```

**Side Effects:**
- WebSocket event `new_complaint` broadcast to ward officers
- Initial Grief Score calculated and cached in Redis
- Trust Ledger entry created

---

#### `GET /api/complaints/{complaint_id}`

Get complaint details.

**Authentication:** ✅ Required
- Citizens can only view their own complaints
- Officers can view all complaints

**Response (200 OK):**
```json
{
  "complaint_id": "CMP-2026-03-27-A1B2C3",
  "description": "Large pothole on MG Road...",
  "complaint_type": "Roads & Infrastructure",
  "severity": 4,
  "status": "filed",
  "lat": 28.6519,
  "lng": 77.1909,
  "ward_id": "W7",
  "photo_url": "https://storage.example.com/photo123.jpg",
  "filed_at": "2026-03-27T06:00:00Z",
  "assigned_at": null,
  "resolved_at": null,
  "citizen_id": "usr_abc123",
  "assigned_officer_id": null,
  "assigned_officer_name": null,
  "grief_score": 12.5,
  "ai_classification": {
    "complaint_type": "Roads & Infrastructure",
    "severity": 4,
    "department": "Public Works Department (PWD)",
    "confidence": 0.92
  },
  "dna_cluster_id": "ROAD_W7_cluster_1",
  "cascade_chain": ["NODE-042", "NODE-043", "NODE-044"]
}
```

**Complaint Status Flow:**
```
filed → assigned → in_progress → resolved → closed
                                     ↓
                                 disputed → assigned (re-opened)
```

---

#### `PATCH /api/complaints/{complaint_id}/resolve`

Officer marks complaint as resolved.

**Authentication:** ✅ Required (officer only)

**Request Body:**
```json
{
  "resolution_notes": "Pothole filled with asphalt. Road resurfaced."
}
```

**Response (200 OK):**
```json
{
  "complaint_id": "CMP-2026-03-27-A1B2C3",
  "status": "resolved",
  "resolved_at": "2026-03-27T14:30:00Z",
  "message": "Citizen notified for confirmation"
}
```

**Side Effects:**
- WebSocket notification sent to citizen
- Trust Ledger entry created

---

#### `POST /api/complaints/{complaint_id}/confirm`

Citizen confirms the resolution worked.

**Authentication:** ✅ Required (citizen, own complaint only)

**Request Body:**
```json
{
  "rating": 4
}
```

**Response (200 OK):**
```json
{
  "complaint_id": "CMP-2026-03-27-A1B2C3",
  "status": "closed",
  "message": "Thank you for confirming"
}
```

**Side Effects:**
- Grief Score cleared from Redis
- Trust Ledger entry (`citizen_confirmed`) created
- Officer trust score updated positively

---

#### `POST /api/complaints/{complaint_id}/dispute`

Citizen disputes the resolution (issue persists).

**Authentication:** ✅ Required (citizen, own complaint only)

**Request Body:**
```json
{
  "dispute_reason": "Pothole was only partially filled. Still dangerous."
}
```

**Response (200 OK):**
```json
{
  "complaint_id": "CMP-2026-03-27-A1B2C3",
  "status": "disputed",
  "message": "Complaint re-opened and escalated"
}
```

**Side Effects:**
- Complaint re-opened with escalation flag
- Trust Ledger entry (`citizen_disputed`) created
- Officer trust score updated negatively

---

### 4. Twin Router

**Prefix:** `/api/twin`

Digital Twin interface for infrastructure visualization.

#### `GET /api/twin/nodes`

Get infrastructure nodes for a ward.

**Authentication:** ✅ Required (officer)

**Query Parameters:**
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `ward` | string | ✅ | Ward identifier |

**Response (200 OK):**
```json
{
  "nodes": [
    {
      "node_id": "NODE-001",
      "label": "Main Water Pump Station",
      "type": "water_pump",
      "lat": 28.6519,
      "lng": 77.1909,
      "health_score": 72.5,
      "complaint_count": 3,
      "last_maintenance": "2026-02-15"
    }
  ],
  "total": 45,
  "ward_id": "W7"
}
```

---

#### `GET /api/twin/nodes/{node_id}`

Get detailed node information.

**Authentication:** ✅ Required (officer)

**Response (200 OK):**
```json
{
  "node_id": "NODE-001",
  "label": "Main Water Pump Station",
  "type": "water_pump",
  "lat": 28.6519,
  "lng": 77.1909,
  "health_score": 72.5,
  "complaint_count": 3,
  "cascade_chain": [
    {
      "node_id": "NODE-002",
      "label": "Distribution Line A",
      "impact_probability": 0.85
    },
    {
      "node_id": "NODE-003",
      "label": "Residential Block Supply",
      "impact_probability": 0.72
    }
  ],
  "historical_incidents": 12,
  "avg_resolution_time_days": 3.2
}
```

---

#### `GET /api/twin/brief`

Get morning brief for officers.

**Authentication:** ✅ Required (officer)

**Query Parameters:**
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `ward` | string | ✅ | Ward identifier |

**Response (200 OK):**
```json
{
  "brief_id": "BRIEF-2026-03-27-W7",
  "ward_id": "W7",
  "generated_at": "2026-03-27T06:00:00Z",
  "summary": "Good morning! Today's priority: 3 critical drainage issues in Sector 4...",
  "immediate_attention": [
    {
      "node_id": "NODE-042",
      "issue": "Blocked main drain",
      "grief_score": 67.5,
      "affected_population": 2500
    }
  ],
  "monitoring": [
    {
      "node_id": "NODE-015",
      "issue": "Transformer overload warning",
      "risk_level": "medium"
    }
  ],
  "achievements_yesterday": [
    "Resolved 12 complaints",
    "Average resolution time: 2.3 days"
  ]
}
```

---

#### `POST /api/twin/brief/acknowledge`

Acknowledge reading the morning brief.

**Authentication:** ✅ Required (officer)

**Request Body:**
```json
{
  "brief_id": "BRIEF-2026-03-27-W7"
}
```

**Response (200 OK):**
```json
{
  "message": "Brief acknowledged",
  "acknowledged_at": "2026-03-27T07:15:00Z"
}
```

---

### 5. Infrastructure Router

**Prefix:** `/api/infrastructure`

Raw infrastructure graph data and analytics.

#### `GET /api/infrastructure/nodes/{node_id}/health`

Get node health status.

**Authentication:** None

**Response (200 OK):**
```json
{
  "id": "NODE-001",
  "label": "Main Water Pump Station",
  "type": "water_pump",
  "health_score": 72.5,
  "status": "warning",
  "factors": {
    "age_factor": 0.8,
    "complaint_factor": 0.7,
    "maintenance_factor": 0.9
  },
  "last_updated": "2026-03-27T05:00:00Z"
}
```

**Health Status Levels:**
| Score | Status | Color |
|-------|--------|-------|
| 80-100 | `healthy` | 🟢 Green |
| 60-79 | `warning` | 🟡 Yellow |
| 40-59 | `degraded` | 🟠 Orange |
| 0-39 | `critical` | 🔴 Red |

---

#### `GET /api/infrastructure/nodes/{node_id}/cascade`

Get cascade failure prediction chain.

**Authentication:** None

**Query Parameters:**
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `depth` | int | 3 | Max depth to traverse (1-10) |

**Response (200 OK):**
```json
[
  {
    "node_id": "NODE-002",
    "label": "Distribution Line A",
    "depth": 1,
    "impact_probability": 0.85,
    "affected_population": 500
  },
  {
    "node_id": "NODE-003",
    "label": "Residential Block Supply",
    "depth": 2,
    "impact_probability": 0.72,
    "affected_population": 1200
  }
]
```

---

#### `GET /api/infrastructure/nodes/{node_id}/neighbours`

Get directly connected nodes.

**Authentication:** None

**Response (200 OK):**
```json
[
  {
    "node_id": "NODE-002",
    "label": "Distribution Line A",
    "relationship": "FEEDS",
    "direction": "outgoing"
  },
  {
    "node_id": "NODE-000",
    "label": "City Water Main",
    "relationship": "FEEDS",
    "direction": "incoming"
  }
]
```

---

#### `GET /api/infrastructure/zones/{ward_id}/nodes`

Get all nodes in a ward/zone.

**Authentication:** None

**Response (200 OK):**
```json
[
  {
    "id": "NODE-001",
    "label": "Main Water Pump Station",
    "type": "water_pump",
    "health_score": 72.5,
    "lat": 28.6519,
    "lng": 77.1909,
    "complaint_count": 3
  }
]
```

---

#### `GET /api/infrastructure/zones/{ward_id}/coordinates`

Get compact coordinate list for map rendering.

**Authentication:** None

**Response (200 OK):**
```json
[
  {"id": "NODE-001", "lat": 28.6519, "lng": 77.1909, "health": 72.5},
  {"id": "NODE-002", "lat": 28.6521, "lng": 77.1911, "health": 85.0}
]
```

---

#### `GET /api/infrastructure/graph/summary`

Get overall graph statistics.

**Authentication:** None

**Response (200 OK):**
```json
{
  "total_nodes": 120,
  "total_edges": 90,
  "critical_nodes": 5,
  "warning_nodes": 12,
  "healthy_nodes": 103,
  "avg_health_score": 78.3,
  "node_types": {
    "water_pump": 15,
    "drain": 25,
    "transformer": 20,
    "road_segment": 40,
    "streetlight": 20
  }
}
```

---

### 6. Trust Router

**Prefix:** `/api/trust`

Trust Ledger and accountability metrics.

#### `POST /api/trust/record`

Record a trust event to the ledger.

**Authentication:** None (for flexibility, should be called internally)

**Request Body:**
```json
{
  "complaint_id": "CMP-2026-03-27-A1B2C3",
  "ward_id": "W7",
  "event_type": "citizen_confirmed_fix",
  "actor": "citizen",
  "notes": "Citizen verified pothole repair"
}
```

**Valid Event Types:**
- `citizen_confirmed_fix`
- `citizen_disputed_fix`
- `officer_resolved`
- `auto_escalated`
- `proactive_action`

**Response (201 Created):**
```json
{
  "id": "trust_evt_xyz789",
  "recorded_at": "2026-03-27T14:45:00Z"
}
```

---

#### `GET /api/trust/score/{ward_id}`

Get trust dimensions for a ward.

**Authentication:** None

**Response (200 OK):**
```json
{
  "ward_id": "W7",
  "resolution_authenticity": 78.5,
  "proactive_rate": 32.0,
  "recurrence_prevention": 85.0,
  "response_equity": 72.5,
  "moral_alert_response": 65.0,
  "overall_score": 66.6,
  "computed_at": "2026-03-27T06:00:00Z"
}
```

**Trust Dimensions Explained:**

| Dimension | Description |
|-----------|-------------|
| `resolution_authenticity` | % of resolutions confirmed by citizens (vs disputed) |
| `proactive_rate` | % of issues fixed proactively before complaints |
| `recurrence_prevention` | % of issues that don't reoccur within 30 days |
| `response_equity` | Fairness across different areas (slums vs affluent) |
| `moral_alert_response` | Response rate to high-grief moral alerts |

---

#### `GET /api/trust/trend/{ward_id}`

Get 12-week trust score trend for charts.

**Authentication:** None

**Response (200 OK):**
```json
[
  {"week": "2026-01-06", "overall_score": 62.5},
  {"week": "2026-01-13", "overall_score": 64.0},
  {"week": "2026-01-20", "overall_score": 63.5},
  {"week": "2026-01-27", "overall_score": 65.0}
]
```

---

#### `GET /api/trust/narratives/{ward_id}`

Get top suffering stories (anonymized).

**Authentication:** None

**Response (200 OK):**
```json
[
  {
    "id": "CMP-001",
    "complaint_type": "Water & Drainage",
    "description": "Family of 5 without water supply for 12 days...",
    "days_open": 12,
    "severity_estimate": "critical"
  }
]
```

---

### 7. Voice Router

**Prefix:** `/api/voice`

AI-powered voice-to-complaint extraction.

#### `POST /api/voice/extract`

Extract structured complaint from voice transcript.

**Authentication:** None

**Request Body:**
```json
{
  "transcript": "Mere ghar ke paas ek bada gaddha hai road mein. Teen din se hai. Bohot dangerous hai motorcycles ke liye.",
  "lat": 28.6519,
  "lng": 77.1909,
  "language": "hi"
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `transcript` | string | ✅ | Voice transcript (min 10 chars) |
| `lat` | float | ✅ | GPS latitude |
| `lng` | float | ✅ | GPS longitude |
| `language` | string | ❌ | Source language (default: "en") |

**Response (200 OK):**
```json
{
  "type": "roads",
  "subtype": "pothole",
  "duration": "3 days",
  "severity": 4,
  "description": "Large pothole on road near house. Present for 3 days. Very dangerous for motorcycles.",
  "suggested_ward_id": "W7",
  "confidence": 0.89
}
```

---

### 8. Grief Router

**Prefix:** `/api/grief`

Grief Score calculations and moral alerts.

#### `GET /api/grief/score/{complaint_id}`

Get grief score for a specific complaint.

**Authentication:** None

**Response (200 OK):**
```json
{
  "complaint_id": "CMP-2026-03-27-A1B2C3",
  "grief_score": 45.5,
  "severity": 4,
  "days_open": 5,
  "affected_population": 100,
  "threshold_crossed": false,
  "computed_at": "2026-03-27T06:00:00Z"
}
```

**Grief Score Formula:**
```
grief = time_weight × severity × zone_sensitivity × population_factor × seasonal_multiplier × harm_weight

where:
  time_weight = days + 1 (if days ≤ 30)
              = 30 + (days - 30)^1.5 (if days > 30)  // compounds like debt
  
  harm_weight = varies by complaint type:
    - Public Safety & Emergency: 5.0
    - Water & Drainage: 4.0
    - Electricity & Utilities: 3.5
    - Public Health & Environment: 3.5
    - Roads & Infrastructure: 2.5
    - Solid Waste & Sanitation: 2.0
    - Civic Services & Administration: 2.0
    - Encroachment & Planning: 1.5
```

---

#### `GET /api/grief/ward/{ward_id}`

Get aggregated grief metrics for a ward.

**Authentication:** None

**Response (200 OK):**
```json
{
  "ward_id": "W7",
  "total_grief": 1250.5,
  "avg_grief": 25.0,
  "max_grief": 89.5,
  "complaint_count": 50,
  "critical_count": 8,
  "computed_at": "2026-03-27T06:00:00Z"
}
```

---

#### `GET /api/grief/leaderboard`

Get ward leaderboard ranked by total grief.

**Authentication:** None

**Query Parameters:**
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `limit` | int | 10 | Max results (1-50) |

**Response (200 OK):**
```json
{
  "entries": [
    {
      "rank": 1,
      "ward_id": "W12",
      "ward_name": "Sadar Bazar",
      "total_grief": 2500.5,
      "complaint_count": 85,
      "critical_count": 15,
      "trend": "worsening"
    },
    {
      "rank": 2,
      "ward_id": "W7",
      "ward_name": "Karol Bagh",
      "total_grief": 1250.5,
      "complaint_count": 50,
      "critical_count": 8,
      "trend": "improving"
    }
  ],
  "computed_at": "2026-03-27T06:00:00Z",
  "total_wards": 25
}
```

---

#### `GET /api/grief/alerts`

Get active moral alerts.

**Authentication:** ✅ Required (officer)

**Query Parameters:**
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `ward_id` | string | null | Filter by ward |
| `unacknowledged_only` | bool | false | Only unacknowledged alerts |

**Response (200 OK):**
```json
{
  "alerts": [
    {
      "alert_id": "ALERT_CMP-2026-03-20-XYZ",
      "complaint_id": "CMP-2026-03-20-XYZ",
      "ward_id": "W7",
      "grief_score": 67.5,
      "threshold": 50.0,
      "complaint_type": "Water & Drainage",
      "description": "No water supply in residential block...",
      "days_open": 7,
      "affected_population": 500,
      "ai_narrative": null,
      "triggered_at": "2026-03-27T04:00:00Z",
      "acknowledged": false,
      "acknowledged_by": null,
      "acknowledged_at": null
    }
  ],
  "total": 5,
  "unacknowledged": 3
}
```

---

#### `POST /api/grief/alerts/{alert_id}/respond`

Respond to a moral alert.

**Authentication:** ✅ Required (officer)

**Request Body:**
```json
{
  "alert_id": "ALERT_CMP-2026-03-20-XYZ",
  "response_note": "Dispatching emergency water tanker and repair team",
  "action_taken": "dispatched"
}
```

**Valid Actions:**
- `acknowledged` - Officer has seen the alert
- `dispatched` - Team dispatched to address issue
- `escalated` - Escalated to supervisor
- `deferred` - Deferred with justification

**Response (200 OK):**
```json
{
  "alert_id": "ALERT_CMP-2026-03-20-XYZ",
  "status": "dispatched",
  "responded_at": "2026-03-27T07:30:00Z",
  "message": "Alert acknowledged. Action: dispatched"
}
```

---

### 9. Clusters Router

**Prefix:** `/api/clusters`

DNA clustering of related complaints.

#### `GET /api/clusters`

List active complaint clusters.

**Authentication:** ✅ Required (officer)

**Query Parameters:**
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `ward_id` | string | ✅ | Ward identifier |

**Response (200 OK):**
```json
{
  "clusters": [
    {
      "cluster_id": "Water & Drainage_W7",
      "complaint_type": "Water & Drainage",
      "complaint_count": 8,
      "total_grief": 320.5,
      "avg_grief": 40.0,
      "centroid_lat": 28.6520,
      "centroid_lng": 77.1910,
      "radius_meters": 250
    }
  ],
  "ward_id": "W7",
  "total_clusters": 5
}
```

---

#### `GET /api/clusters/{cluster_id}`

Get cluster details with member complaints.

**Authentication:** ✅ Required (officer)

**Response (200 OK):**
```json
{
  "cluster_id": "Water & Drainage_W7",
  "complaint_type": "Water & Drainage",
  "complaints": [
    {
      "complaint_id": "CMP-001",
      "description": "No water supply...",
      "grief_score": 45.0,
      "days_open": 5
    }
  ],
  "root_cause_hypothesis": "Main supply line blockage affecting Sector 4",
  "recommended_action": "Inspect main valve at NODE-042"
}
```

---

#### `POST /api/clusters/merge`

Merge two related clusters.

**Authentication:** ✅ Required (officer)

**Request Body:**
```json
{
  "source_cluster_id": "Water & Drainage_W7_A",
  "target_cluster_id": "Water & Drainage_W7_B",
  "reason": "Both clusters affected by same main line issue"
}
```

**Response (200 OK):**
```json
{
  "merged_cluster_id": "Water & Drainage_W7_B",
  "complaint_count": 15,
  "message": "Clusters merged successfully"
}
```

---

### 10. Strike List Router

**Prefix:** `/api/strikelist`

Prioritized action queue for officers.

#### `GET /api/strikelist`

Get prioritized strike list.

**Authentication:** ✅ Required (officer)

**Query Parameters:**
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `ward_id` | string | ✅ | Ward identifier |
| `limit` | int | ❌ | Max items (default: 20) |

**Response (200 OK):**
```json
{
  "items": [
    {
      "rank": 1,
      "complaint_id": "CMP-2026-03-20-XYZ",
      "node_id": "NODE-042",
      "priority_score": 85.5,
      "grief_component": 67.5,
      "cascade_risk": 0.75,
      "complaint_type": "Water & Drainage",
      "description": "No water supply in residential block...",
      "days_open": 7,
      "status": "pending",
      "suggested_team": "Water Emergency Response"
    }
  ],
  "total": 25,
  "ward_id": "W7",
  "generated_at": "2026-03-27T06:00:00Z"
}
```

**Priority Score Formula:**
```
priority = (grief_score × 0.6) + (cascade_risk × 100 × 0.3) + (equity_factor × 0.1)
```

---

#### `POST /api/strikelist/dispatch`

Mark item as dispatched.

**Authentication:** ✅ Required (officer)

**Request Body:**
```json
{
  "item_id": "CMP-2026-03-20-XYZ",
  "team_id": "TEAM-WATER-01",
  "notes": "Dispatching with emergency priority"
}
```

**Response (200 OK):**
```json
{
  "item_id": "CMP-2026-03-20-XYZ",
  "status": "dispatched",
  "dispatched_at": "2026-03-27T07:45:00Z",
  "team_id": "TEAM-WATER-01"
}
```

---

### 11. Chat Router

**Prefix:** `/api/chat`

AI-powered Q&A for officers.

#### `POST /api/chat`

Ask questions about ward data.

**Authentication:** ✅ Required (officer)

**Request Body:**
```json
{
  "message": "What are the most critical issues in Ward W7 right now?",
  "ward_id": "W7"
}
```

**Response (200 OK):**
```json
{
  "response": "Based on current data for Ward W7:\n\n**Critical Issues (Grief > 50):**\n1. Water supply disruption in Sector 4 (Grief: 67.5, 7 days open)\n2. Main drain blockage near market (Grief: 55.0, 5 days open)\n\n**Recommended Priority:**\nAddress the water supply issue first as it affects 500+ residents and has cascade risk to 3 connected nodes.",
  "sources": [
    {"type": "complaint", "id": "CMP-001", "relevance": 0.95},
    {"type": "node", "id": "NODE-042", "relevance": 0.88}
  ],
  "generated_at": "2026-03-27T07:50:00Z"
}
```

---

### 12. Jobs Router

**Prefix:** `/api/jobs`

Background job monitoring and control.

#### `GET /api/jobs/status`

Get status of all background jobs.

**Authentication:** ✅ Required (officer)

**Response (200 OK):**
```json
{
  "jobs": [
    {
      "job_id": "hourly_grief",
      "name": "Hourly Grief Score Update",
      "schedule": "every 1 hour",
      "last_run": "2026-03-27T07:00:00Z",
      "next_run": "2026-03-27T08:00:00Z",
      "status": "idle",
      "last_result": "success"
    },
    {
      "job_id": "nightly_clusters",
      "name": "Nightly DNA Clustering",
      "schedule": "daily at 02:00",
      "last_run": "2026-03-27T02:00:00Z",
      "next_run": "2026-03-28T02:00:00Z",
      "status": "idle",
      "last_result": "success"
    }
  ],
  "scheduler_status": "running"
}
```

---

#### `POST /api/jobs/trigger/{job_id}`

Manually trigger a background job.

**Authentication:** ✅ Required (officer)

**Valid Job IDs:**
- `hourly_grief`
- `hourly_health`
- `nightly_clusters`
- `nightly_report`
- `morning_briefs`

**Response (200 OK):**
```json
{
  "job_id": "hourly_grief",
  "status": "triggered",
  "message": "Job hourly_grief triggered successfully"
}
```

---

### 13. Seed Status Router

**Prefix:** `/api/seed`

Check graph database seeding status.

#### `GET /api/seed/status`

Get Neo4j seeding status.

**Authentication:** None

**Response (200 OK):**
```json
{
  "seeded": true,
  "node_count": 120,
  "edge_count": 90,
  "last_seed": "2026-03-25T10:00:00Z",
  "source": "OpenStreetMap (Karol Bagh Ward)"
}
```

---

## WebSocket API

Real-time updates via WebSocket connection.

### Connection

```javascript
const ws = new WebSocket('ws://localhost:8000/ws/{ward_id}');

ws.onopen = () => {
  console.log('Connected to ward updates');
};

ws.onmessage = (event) => {
  const data = JSON.parse(event.data);
  console.log('Received:', data);
};
```

### Event Types

#### `new_complaint`
Broadcast when a new complaint is filed in the ward.

```json
{
  "event": "new_complaint",
  "complaint_id": "CMP-2026-03-27-A1B2C3",
  "complaint_type": "Roads & Infrastructure",
  "grief_score": 12.5,
  "lat": 28.6519,
  "lng": 77.1909,
  "severity": 4
}
```

#### `complaint_resolved`
Broadcast when a complaint is resolved.

```json
{
  "event": "complaint_resolved",
  "complaint_id": "CMP-2026-03-27-A1B2C3",
  "resolved_by": "Officer Sharma",
  "resolution_notes": "Pothole filled"
}
```

#### `grief_alert`
Broadcast when a complaint crosses the grief threshold.

```json
{
  "event": "grief_alert",
  "alert_id": "ALERT_CMP-001",
  "complaint_id": "CMP-001",
  "grief_score": 55.0,
  "threshold": 50.0
}
```

#### `node_health_update`
Broadcast when infrastructure node health changes significantly.

```json
{
  "event": "node_health_update",
  "node_id": "NODE-042",
  "old_health": 65.0,
  "new_health": 45.0,
  "status": "degraded"
}
```

---

## Background Jobs

Automated tasks running on schedule via APScheduler.

| Job ID | Name | Schedule | Description |
|--------|------|----------|-------------|
| `hourly_grief` | Grief Score Update | Every hour | Recalculates grief scores for all open complaints |
| `hourly_health` | Node Health Refresh | Every hour | Updates infrastructure node health scores in Redis |
| `nightly_clusters` | DNA Clustering | Daily 2:00 AM | Runs DBSCAN clustering on recent complaints |
| `nightly_report` | Daily Report | Daily 2:30 AM | Generates summary report for supervisors |
| `morning_briefs` | Morning Briefs | Daily 6:00 AM | Generates morning briefings for officers |

### Job Flow Diagram

```
┌─────────────────────────────────────────────────────────────────┐
│                      Every Hour                                  │
│  ┌─────────────────┐         ┌─────────────────┐                │
│  │  hourly_grief   │         │  hourly_health  │                │
│  │                 │         │                 │                │
│  │ • Query open    │         │ • Query Neo4j   │                │
│  │   complaints    │         │   node health   │                │
│  │ • Recalculate   │         │ • Update Redis  │                │
│  │   grief scores  │         │   cache         │                │
│  │ • Update Redis  │         │ • Broadcast     │                │
│  │ • Check alerts  │         │   changes       │                │
│  └─────────────────┘         └─────────────────┘                │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────┐
│                      Nightly (2:00-2:30 AM)                      │
│  ┌─────────────────┐         ┌─────────────────┐                │
│  │ nightly_clusters│         │  nightly_report │                │
│  │     (2:00 AM)   │         │    (2:30 AM)    │                │
│  │                 │         │                 │                │
│  │ • Load recent   │         │ • Aggregate     │                │
│  │   complaints    │         │   daily stats   │                │
│  │ • Run DBSCAN    │         │ • Generate      │                │
│  │ • Update        │         │   summary       │                │
│  │   cluster IDs   │         │ • Store report  │                │
│  └─────────────────┘         └─────────────────┘                │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────┐
│                      Morning (6:00 AM)                           │
│  ┌─────────────────────────────────────────────────────────┐    │
│  │                    morning_briefs                        │    │
│  │                                                          │    │
│  │ • Query critical complaints per ward                     │    │
│  │ • Generate AI-powered brief using Gemini                 │    │
│  │ • Store briefs for officer retrieval                     │    │
│  │ • Optionally send push notifications                     │    │
│  └─────────────────────────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────────────┘
```

---

## Data Models

### User

```typescript
interface User {
  user_id: string;           // Primary key
  email: string;             // Unique
  name: string;
  role: 'citizen' | 'officer' | 'supervisor';
  ward_id?: string;
  phone?: string;
  department?: string;       // For officers
  prevention_credits: number;
  is_active: boolean;
  created_at: datetime;
}
```

### Complaint

```typescript
interface Complaint {
  complaint_id: string;      // Primary key
  description: string;
  complaint_type: string;
  severity: 1 | 2 | 3 | 4 | 5;
  status: 'filed' | 'assigned' | 'in_progress' | 'resolved' | 'closed' | 'disputed';
  lat: number;
  lng: number;
  ward_id: string;
  citizen_id: string;        // Foreign key → User
  assigned_officer_id?: string;
  photo_url?: string;
  voice_recording_url?: string;
  filed_at: datetime;
  assigned_at?: datetime;
  resolved_at?: datetime;
  confirmed_at?: datetime;
  grief_score: number;
  grief_score_updated_at: datetime;
  sla_deadline: datetime;
  ai_classification: object;
  dna_cluster_id?: string;
  resolution_notes?: string;
  dispute_reason?: string;
}
```

### Trust Ledger Entry

```typescript
interface TrustLedgerEntry {
  id: string;                // Primary key
  action_type: string;
  actor_id: string;
  actor_role: string;
  entity_id: string;
  entity_type: string;
  metadata: object;
  timestamp: datetime;
  previous_hash: string;     // SHA-256 of previous entry
  hash: string;              // SHA-256 of this entry
}
```

### Infrastructure Node (Neo4j)

```typescript
interface InfrastructureNode {
  node_id: string;           // Primary key
  label: string;
  type: string;
  lat: number;
  lng: number;
  ward_id: string;
  health_score: number;      // 0-100
  complaint_count: number;
  last_maintenance?: datetime;
  // Relationships: AFFECTS, FEEDS, CONNECTS
}
```

---

## Error Codes

| HTTP Code | Meaning | Common Causes |
|-----------|---------|---------------|
| 400 | Bad Request | Invalid JSON, business logic violation |
| 401 | Unauthorized | Missing/invalid/expired JWT token |
| 403 | Forbidden | Insufficient role permissions |
| 404 | Not Found | Resource doesn't exist |
| 422 | Unprocessable Entity | Validation error (wrong types, missing fields) |
| 500 | Internal Server Error | Server-side error (check logs) |

### Error Response Format

```json
{
  "detail": "Human-readable error message"
}
```

### Validation Error Format (422)

```json
{
  "detail": [
    {
      "loc": ["body", "severity"],
      "msg": "ensure this value is less than or equal to 5",
      "type": "value_error.number.not_le"
    }
  ]
}
```

---

## Rate Limits & Best Practices

### Rate Limits

| Endpoint Category | Limit |
|-------------------|-------|
| Auth endpoints | 10 requests/minute |
| Read endpoints | 100 requests/minute |
| Write endpoints | 30 requests/minute |
| AI endpoints (chat, voice) | 10 requests/minute |

### Best Practices

1. **Cache responses** - Use `If-Modified-Since` headers where supported
2. **Batch requests** - Combine multiple operations when possible
3. **WebSocket for real-time** - Use WebSocket instead of polling for live updates
4. **Handle 429** - Implement exponential backoff on rate limit errors
5. **Validate client-side** - Validate inputs before sending to reduce 422 errors

### Example: Polling vs WebSocket

```javascript
// ❌ BAD: Polling every second
setInterval(() => {
  fetch('/api/complaints?ward=W7');
}, 1000);

// ✅ GOOD: WebSocket subscription
const ws = new WebSocket('ws://localhost:8000/ws/W7');
ws.onmessage = (e) => handleUpdate(JSON.parse(e.data));
```

---

## Quick Reference

### Common Workflows

#### 1. Citizen Files Complaint

```
POST /api/auth/login → GET token
POST /api/complaints → File complaint
GET /api/complaints/{id} → Track status
POST /api/complaints/{id}/confirm → Confirm resolution
```

#### 2. Officer Morning Routine

```
POST /api/auth/login → GET token
GET /api/twin/brief?ward=W7 → Read morning brief
POST /api/twin/brief/acknowledge → Acknowledge
GET /api/grief/alerts → Check moral alerts
GET /api/strikelist?ward_id=W7 → Get priority queue
POST /api/strikelist/dispatch → Dispatch team
```

#### 3. Real-time Dashboard

```javascript
// Connect WebSocket
const ws = new WebSocket('ws://localhost:8000/ws/W7');

// Initial data load
const [nodes, complaints, grief] = await Promise.all([
  fetch('/api/infrastructure/zones/W7/nodes'),
  fetch('/api/complaints?ward_id=W7'),
  fetch('/api/grief/ward/W7')
]);

// Handle real-time updates
ws.onmessage = (e) => {
  const event = JSON.parse(e.data);
  switch(event.event) {
    case 'new_complaint': addComplaintToMap(event); break;
    case 'grief_alert': showAlert(event); break;
    case 'node_health_update': updateNodeColor(event); break;
  }
};
```

---

## Support

For issues or questions:
- **GitHub Issues:** [repository-url]/issues
- **Email:** team@nagarmirror.in
- **Documentation:** This document

---

*Generated for India Innovates 2026 Hackathon*
