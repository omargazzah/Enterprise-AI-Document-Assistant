import dotenv from 'dotenv';

dotenv.config();

// Centralized configuration keeps environment access predictable and easy to audit.
export const config = {
  port: process.env.PORT || 4000,
  databaseUrl: process.env.DATABASE_URL || 'postgresql://postgres:postgres@localhost:5432/enterprise_ai',
  jwtSecret: process.env.JWT_SECRET || 'change-me-in-production',
  pythonServiceUrl: process.env.PYTHON_SERVICE_URL || 'http://localhost:8000',
  uploadDir: process.env.UPLOAD_DIR || 'uploads'
};

