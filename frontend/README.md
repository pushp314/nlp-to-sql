# NLP to SQL Converter

A powerful Django and React application that allows users to interact with their MySQL databases using natural language queries, generate ER diagrams, and create ORM schemas.

## Features

- Natural language processing for converting English queries to SQL
- MySQL database connection and schema introspection
- ER diagram generation using Mermaid syntax
- ORM schema generation from database tables
- Interactive query interface with history tracking
- Results display with formatting options
- Database structure visualization

## Setup Instructions

### Prerequisites

- Node.js (v14+) 
- Python (v3.8+)
- MySQL database

### Installation

1. Clone the repository

2. Install frontend dependencies:
```
npm install
```

3. Install backend dependencies:
```
pip install -r requirements.txt
```

4. Set up the database:
```
cd backend
python manage.py migrate
```

### Running the Application

1. Start the backend server:
```
cd backend
python manage.py runserver
```

2. Start the frontend development server:
```
npm run dev
```

3. Access the application at http://localhost:5173

## Usage

1. Connect to your MySQL database by providing connection details
2. Enter natural language queries like "Show all users"
3. View the generated SQL query and execution results
4. Generate ER diagrams or ORM models for your database

## License

MIT