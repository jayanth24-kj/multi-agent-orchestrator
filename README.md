# ORCHESTRAI | Multi-Agent Intelligence Platform

> AI-powered multi-agent workflow service for sales analytics and business intelligence. Ask questions in natural language and let a coordinated team of AI agents turn your data into insights.

---

## 📸 Screenshots

The full-page screenshots are shown once below.

<img src="./docs/screenshots/overview.png" alt="ORCHESTRAI Overview" width="100%">

<img src="./docs/screenshots/ai-workspace.png" alt="AI Workspace" width="100%">

<img src="./docs/screenshots/analytics.png" alt="Sales Analytics Dashboard" width="100%">

<img src="./docs/screenshots/agent-monitor.png" alt="Agent Monitor" width="100%">

> Captured from the application at http://127.0.0.1:3000/

---

## 📋 Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Agent Pipeline](#agent-pipeline)
- [Key Features](#key-features)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Prerequisites](#prerequisites)
- [Installation & Setup](#installation--setup)
- [Configuration](#configuration)
- [Using the Web App](#using-the-web-app)
- [API Endpoints](#api-endpoints)
- [Database Schema](#database-schema)
- [Screenshots](#screenshots)
- [Troubleshooting](#troubleshooting)
- [License](#license)

---

## 🎯 Overview

ORCHESTRAI is a **Multi-Agent Intelligence Platform** that enables users to interact with business sales data using natural language. The platform coordinates multiple specialized AI agents — a Supervisor, Sales Analyst, Geography Analyst, SQL Agent, MCP Server, and Response Agent — to understand user queries, generate and execute SQL, analyze results, and return business-oriented answers.

The web application is live at: **[http://127.0.0.1:3000/](http://127.0.0.1:3000/)**

### What it does

- Accepts natural language questions about sales data (products, customers, warehouses, revenue, etc.)
- Routes each query through a LangGraph-based multi-agent workflow
- Generates read-only SQL queries executed against a PostgreSQL database
- Returns answers with supporting data, charts, and generated SQL
- Provides a sales analytics dashboard with interactive filters and visualizations

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         Frontend (React + Vite)                 │
│              http://127.0.0.1:3000  (port 3000)                 │
└─────────────────────────────────────────────────────────────────┘
                              │
                              │ HTTP / JSON
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                      Backend (FastAPI)                          │
│                    http://127.0.0.1:8000  (port 8000)           │
│                                                                 │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────┐      │
│  │  Chat Router│  │ Analytics   │  │   Exception         │      │
│  │  POST /chat │  │ GET /analytics│  │   Handlers        │      │
│  └──────┬──────┘  └──────┬──────┘  └─────────────────────┘      │
│         │                │                                      │
│         ▼                ▼                                      │
│  ┌─────────────────────────────────────────────────────────┐    │
│  │              LangGraph Multi-Agent Workflow             │    │
│  │                                                         │    │
│  │  Supervisor → [Sales Analyst / Geography / SQL Agent]   │    │
│  │         → MCP Server → Response Agent → END             │    │
│  └─────────────────────────────────────────────────────────┘    │
│         │                                                       │
│         ▼                                                       │
│  ┌─────────────────────────────────────────────────────────┐    │
│  │              LLM Providers (with fallback)              │    │
│  │  NVIDIA Nemotron → Groq → Gemini                        │    │
│  └─────────────────────────────────────────────────────────┘    │
│         │                                                       │
│         ▼                                                       │
│  ┌─────────────────────────────────────────────────────────┐    │
│  │              PostgreSQL (port 5432)                     │    │
│  │  • orchestrai_business  (app data)                      │    │
│  │  • orchestrai_checkpoints (LangGraph state)             │    │
│  │  • Read-only role for analytics queries                 │    │
│  └─────────────────────────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────────────┘
```

### Infrastructure Components

| Component | Technology | Purpose |
|-----------|-----------|---------|
| Frontend | React 19 + Vite + Tailwind CSS | User interface |
| Backend | FastAPI (Python 3.12) | REST API server |
| Orchestration | LangGraph | Multi-agent workflow engine |
| Database | PostgreSQL 17 | Business data + checkpoints |
| LLM Providers | NVIDIA, Groq, Gemini | AI model inference |
| MCP | Model Context Protocol | Secure database tool execution |
| Migrations | Alembic | Database schema versioning |
| Container | Docker + Docker Compose | Deployment |

---

## 🤖 Agent Pipeline

The LangGraph workflow routes each user request through specialized agents:

```
START → Supervisor → [Specialized Agent] → Response Agent → END
```

### Agents

| Agent | Role | Icon |
|-------|------|------|
| **Supervisor** | Classifies and routes incoming requests to the right specialist | 🌐 |
| **Sales Analyst** | Sales intelligence and business insights | 📊 |
| **Geography Analyst** | Customer-state and warehouse-state sales analysis | 📈 |
| **SQL Agent** | Natural language to SQL generation | 🗄️ |
| **MCP Server** | Secure database tool execution | 🖥️ |
| **Response Agent** | Natural language answer generation | 💬 |

---

## ✨ Key Features

### 1. AI Workspace (Natural Language Chat)

Ask questions about your sales data in plain English. The multi-agent system coordinates to understand, query, analyze, and answer.

**Example queries:**
- "Which product has the highest revenue?"
- "Which customer state has the highest revenue?"
- "Show me the total sales revenue."
- "What is the total quantity sold?"

### 2. Sales Analytics Dashboard

Interactive analytics with filters for date range, product, customer state, and warehouse state. Includes revenue trends, product performance, geographic breakdowns, and monthly performance tables.

### 3. Agent Monitor

View the configured multi-agent architecture and infrastructure components (MCP Server, database, LLM providers).

### 4. Generated SQL Transparency

Every SQL query generated by the SQL Agent is displayed in the response, with a one-click copy button.

### 5. Multi-LLM Provider Fallback

The system automatically falls back between NVIDIA Nemotron, Groq, and Gemini if a provider fails.

---

## 🛠️ Tech Stack

| Layer | Technology | Version |
|-------|-----------|---------|
| Frontend | React | 19.3.1 |
| Frontend Build | Vite | 8.4.3 |
| Styling | Tailwind CSS | 4.3.5 |
| Charts | Recharts | 3.11.3 |
| Icons | Lucide React | 1.92.0 |
| Animations | Framer Motion | 15.0.2 |
| HTTP Client | Axios | 1.22.0 |
| Backend | FastAPI | 0.168.0 |
| ASGI Server | Uvicorn | 0.56.0 |
| Orchestration | LangGraph | 1.3.0 |
| LLM Framework | LangChain Core | 1.9.4 |
| Database | PostgreSQL | 17 |
| SQL Toolkit | SQLAlchemy | 2.1.10 |
| Migrations | Alembic | 1.20.1 |
| MCP | Model Context Protocol | 1.30.0 |
| LLM Providers | NVIDIA, Groq, Gemini | — |

---

## 📁 Project Structure

```
multi-agent-orchestrator/
├── README.md                          # This file
├── docker-compose.yml                 # Multi-service Docker Compose
├── requirements.txt                   # Python dependencies
├── alembic.ini                        # Alembic migration config
├── alembic/                           # Database migrations
│   └── versions/
├── app/                               # Backend application
│   ├── main.py                        # FastAPI entry point
│   ├── config.py                      # Settings & environment config
│   ├── logging_config.py              # Logging setup
│   ├── database/                      # Database layer
│   │   ├── db.py                      # PostgreSQL connections
│   │   ├── readonly_sql.py            # Read-only SQL execution & validation
│   │   ├── init_db.py                 # Database initializer
│   │   ├── init_checkpoints.py        # LangGraph checkpoint schema
│   │   ├── seed.py                    # Seed data
│   │   └── models.py                  # SQLAlchemy models
│   ├── orchestrator/                  # LangGraph workflow
│   │   ├── graph.py                   # Workflow graph definition
│   │   ├── nodes.py                   # Agent node implementations
│   │   └── state.py                   # Agent state schema
│   ├── llm/                           # LLM provider clients
│   │   ├── provider.py                # Provider routing with fallback
│   │   ├── nvidia_client.py           # NVIDIA Nemotron client
│   │   ├── groq_client.py             # Groq client
│   │   └── gemini_client.py           # Gemini client
│   ├── services/                      # Business services
│   │   ├── chat_service.py            # Chat message processing
│   │   ├── sales_analytics.py         # Sales analytics queries
│   │   └── sql_agent.py               # SQL agent logic
│   ├── tools/                         # Database tools
│   │   └── sql_tools.py               # Read-only SQL tools
│   ├── mcp_server/                    # MCP server
│   │   └── server.py                  # MCP tool definitions
│   ├── routers/                       # API route handlers
│   │   ├── chat.py                    # Chat endpoint
│   │   └── analytics.py               # Analytics endpoint
│   ├── schemas/                       # Pydantic schemas
│   │   └── chat.py                    # Chat request/response
│   └── utils/                         # Utilities
│       └── currency.py                # Indian currency formatting
├── frontend/                          # React frontend
│   ├── src/
│   │   ├── App.jsx                    # Main React application
│   │   ├── main.jsx                   # React entry point
│   │   ├── index.css                  # Global styles
│   │   └── assets/                    # Static assets
│   ├── dist/                          # Production build
│   ├── Dockerfile                     # Frontend Dockerfile
│   ├── nginx.conf                     # Nginx config
│   ├── package.json                   # Node dependencies
│   └── vite.config.js                 # Vite config
├── docker/                            # Docker configuration
│   └── backend.Dockerfile             # Backend Dockerfile
├── data/                              # Local data directory
│   └── sales.db                       # SQLite database (legacy)
└── .env.example                       # Example environment variables
```

---

## 🔧 Prerequisites

Before you begin, ensure you have the following installed:

- **Docker** (version 20.10+) and **Docker Compose**
- **Python 3.12+** (for local development without Docker)
- **Node.js 22+** and **npm** (for frontend development)
- **Git**

---

## 🚀 Installation & Setup

### Option 1: Docker Compose (Recommended)

1. **Clone the repository:**

   ```bash
   git clone https://github.com/jayanth24-kj/multi-agent-orchestrator.git
   cd multi-agent-orchestrator
   ```

2. **Configure environment variables:**

   Copy the example environment file and fill in your values:

   ```bash
   cp .env.example .env
   ```

   Edit `.env` and set the required values:

   ```ini
   # LLM provider credentials (at least one required)
   NVIDIA_API_KEY=your_nvidia_api_key
   GROQ_API_KEY=your_groq_api_key
   GEMINI_API_KEY=your_gemini_api_key

   # Docker Compose database credentials (all required)
   POSTGRES_PASSWORD=your_postgres_password
   ORCHESTRAI_APP_PASSWORD=your_app_password
   ORCHESTRAI_CHECKPOINT_PASSWORD=your_checkpoint_password
   ORCHESTRAI_CHECKPOINT_MIGRATOR_PASSWORD=your_migrator_password
   ORCHESTRAI_READONLY_PASSWORD=your_readonly_password
   ```

3. **Start all services:**

   ```bash
   docker-compose up -d
   ```

4. **Verify the services are running:**

   ```bash
   docker-compose ps
   ```

5. **Access the application:**

   - **Web App:** http://127.0.0.1:3000/
   - **Backend API:** http://127.0.0.1:8000/
   - **API Docs:** http://127.0.0.1:8000/docs

### Database Initialization (Docker Compose)

After the containers are healthy, initialize the database schema and seed data:

1. **Apply Alembic migrations** to create the retail analytics tables:

   ```bash
   alembic upgrade head
   ```

2. **Seed synthetic retail data** (development only):

   ```bash
   python -m app.database.seed --apply --confirm-seed
   ```

3. **Initialize LangGraph checkpoint schema:**

   ```bash
   python -m app.database.init_checkpoints
   ```

> The `docker/postgres/init/` SQL scripts run automatically on first container start and create the database roles (`orchestrai_app`, `orchestrai_checkpoint`, `orchestrai_checkpoint_migrator`, `orchestrai_readonly`) and the `orchestrai_checkpoints` database.

### Option 2: Local Development (Without Docker)

1. **Backend setup:**

   ```bash
   cd multi-agent-orchestrator
   python -m venv .venv
   .venv\Scripts\activate        # Windows
   source .venv/bin/activate     # macOS/Linux
   pip install -r requirements.txt
   ```

2. **Configure environment:**

   ```bash
   cp .env.example .env
   # Edit .env with your API keys and database URLs
   ```

3. **Start the backend:**

   ```bash
   python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
   ```

4. **Frontend setup:**

   ```bash
   cd frontend
   npm install
   npm run dev
   ```

5. **Access the application:**

   - **Web App:** http://localhost:5173/ (Vite dev server)
   - **Backend API:** http://127.0.0.1:8000/

---

## ⚙️ Configuration

### Environment Variables

| Variable | Description | Required | Default |
|----------|-------------|----------|---------|
| `NVIDIA_API_KEY` | NVIDIA API key | No* | — |
| `GROQ_API_KEY` | Groq API key | No* | — |
| `GEMINI_API_KEY` | Gemini API key | No* | — |
| `NVIDIA_MODEL` | NVIDIA model name | No | `nvidia/nemotron-3.5-super-vl-120b-a12b` |
| `GROQ_MODEL` | Groq model name | No | `openai/gpt-oss-20b` |
| `GEMINI_MODEL` | Gemini model name | No | `gemini-3.5-flash-lite` |
| `APP_NAME` | Application name | No | `Multi-Agent Orchestrator` |
| `APP_ENV` | Environment (development/testing/production) | No | `development` |
| `LOG_LEVEL` | Logging level | No | `INFO` |
| `CORS_ORIGINS` | Allowed CORS origins | No | `http://localhost:5173,http://127.0.0.1:5173` |
| `POSTGRES_PASSWORD` | PostgreSQL admin password | Yes (Docker) | — |
| `ORCHESTRAI_APP_PASSWORD` | App database user password | Yes (Docker) | — |
| `ORCHESTRAI_CHECKPOINT_PASSWORD` | Checkpoint database user password | Yes (Docker) | — |
| `ORCHESTRAI_CHECKPOINT_MIGRATOR_PASSWORD` | Checkpoint migrator password | Yes (Docker) | — |
| `ORCHESTRAI_READONLY_PASSWORD` | Read-only database user password | Yes (Docker) | — |

\* At least one LLM provider API key is required.

### Database Configuration

The application uses three PostgreSQL databases:

| Database | Purpose | Role |
|----------|---------|------|
| `orchestrai_business` | Application business data | `orchestrai_app` (read/write) |
| `orchestrai_checkpoints` | LangGraph conversation state | `orchestrai_checkpoint` (read/write) |
| `orchestrai_business` (read-only) | Analytics queries | `orchestrai_readonly` (read-only) |

---

## 💻 Using the Web App

The application is live at **[http://127.0.0.1:3000/](http://127.0.0.1:3000/)**.

### Navigation

The sidebar provides access to four main sections:

| Section | Description |
|---------|-------------|
| **Overview** | Home page with key metrics, revenue charts, product performance, and agent architecture |
| **AI Workspace** | Natural language chat interface for asking sales questions |
| **Analytics** | Interactive sales analytics dashboard with filters and charts |
| **Agent Monitor** | View the multi-agent architecture and infrastructure components |
| **Settings** | Application configuration and environment information |
| **Help** | Getting started guide and support information |

### AI Workspace

1. Navigate to **AI Workspace** from the sidebar
2. Type a question in the input box (e.g., "Which product has the highest revenue?")
3. Press Enter or click the send button
4. The multi-agent system will:
   - Classify your request (Supervisor)
   - Generate SQL (SQL Agent)
   - Execute the query against PostgreSQL (MCP Server)
   - Analyze results (Sales Analyst / Geography Analyst)
   - Generate a natural language answer (Response Agent)
5. View the answer, supporting data table, and generated SQL

### Analytics Dashboard

1. Navigate to **Analytics** from the sidebar
2. Use filters to narrow down by:
   - Date range (All Time, Last 30 Days, Last 3 Months, Last 6 Months)
   - Product
   - Customer State
   - Warehouse State
3. View key metrics: Total Revenue, Transactions, Units Sold
4. Explore charts: Monthly Revenue, Monthly Units Sold, Product Revenue
5. Review tables: Monthly Performance, Product Breakdown, Customer-State Performance, Warehouse-State Performance
6. Read AI-generated insights and recommendations

---

## 🔌 API Endpoints

### Chat

**POST** `/chat`

Send a natural language message to the multi-agent system.

```json
{
  "message": "Which product has the highest revenue?",
  "conversation_id": "optional-uuid"
}
```

**Response:**

```json
{
  "user_message": "Which product has the highest revenue?",
  "conversation_id": "uuid",
  "response": {
    "answer": "Laptop Model 020 is the leading product with ₹8.66Cr revenue...",
    "data": [...],
    "metadata": {
      "agent": "sql_agent",
      "total_records": 1,
      "generated_sql": "SELECT p.name AS product, SUM(oi.line_total) AS revenue ..."
    }
  },
  "provider_usage": {
    "sql_agent": "nvidia",
    "response": "groq"
  },
  "status": "success"
}
```

### Analytics

**GET** `/analytics/sales-summary`

Get sales analytics with optional filters.

**Query Parameters:**

| Parameter | Type | Description |
|-----------|------|-------------|
| `start_date` | date | Filter from this date (inclusive) |
| `end_date` | date | Filter until this date (inclusive) |
| `product` | string | Filter by product name |
| `customer_state` | string | Filter by customer state |
| `warehouse_state` | string | Filter by warehouse state |

**Response:**

```json
{
  "overall": {
    "total_transactions": 10000,
    "total_units_sold": 49931,
    "total_revenue": 846000000.00
  },
  "product_performance": [...],
  "customer_state_performance": [...],
  "warehouse_state_performance": [...],
  "monthly_performance": [...],
  "insights": [...]
}
```

### Health

**GET** `/health` — Returns service health status.

**GET** `/` — Returns welcome message.

---

## 🗄️ Database Schema

The application uses the following core tables in the `public` schema:

| Table | Description |
|-------|-------------|
| `customers` | Customer information (id, name, email, state, country, segment) |
| `products` | Product catalog (id, sku, name, category_id, price, cost) |
| `warehouses` | Warehouse locations (id, code, name, city, state, capacity) |
| `orders` | Order records (id, order_number, customer_id, warehouse_id, order_date, total) |
| `order_items` | Order line items (id, order_id, product_id, quantity, unit_price, line_total) |
| `categories` | Product categories |
| `suppliers` | Supplier information |
| `campaigns` | Marketing campaigns |
| `payments` | Payment records |
| `shipments` | Shipment tracking |
| `returns` | Return records |
| `return_items` | Return line items |
| `inventory_balances` | Current inventory by warehouse |
| `inventory_movements` | Inventory movement history |

**Key business definitions:**
- **Sales revenue** = `SUM(order_items.line_total)` (includes discounts)
- **Units sold** = `SUM(order_items.quantity)`
- **Customer-state sales** uses `customers.state`
- **Warehouse-state sales** uses `warehouses.state`

---


---

## 🔍 Troubleshooting

| Issue | Solution |
|-------|----------|
| **502 Bad Gateway** on frontend | Backend may not be running. Check `docker-compose ps` and ensure the backend container is healthy. |
| **CORS error** | Verify `CORS_ORIGINS` in `.env` includes your frontend URL. |
| **Missing API key errors** | Ensure at least one LLM provider key (`NVIDIA_API_KEY`, `GROQ_API_KEY`, or `GEMINI_API_KEY`) is set in `.env`. |
| **Database connection errors** | Verify all database passwords are set in `.env` and PostgreSQL container is healthy. |
| **Analytics not loading** | Check that the backend is reachable at http://127.0.0.1:8000/ and the read-only database role is configured. |
| **Container won't start** | Ensure all required environment variables in `.env` are set (see Configuration section). |

### Useful Commands

```bash
# View service status
docker-compose ps

# View backend logs
docker-compose logs backend

# View frontend logs
docker-compose logs frontend

# View database logs
docker-compose logs postgres

# Restart all services
docker-compose restart

# Stop all services
docker-compose down

# Rebuild and restart
docker-compose up -d --build
```

---

## 📄 License

This project is proprietary to ORCHESTRAI | Multi-Agent Intelligence Platform.

---

## 🙌 Support

For help and support, visit the **Help & Support** section in the application sidebar, or contact the platform administrator.

**Application:** [http://127.0.0.1:3000/](http://127.0.0.1:3000/)

**Backend API:** [http://127.0.0.1:8000/](http://127.0.0.1:8000/)

**API Documentation:** [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)