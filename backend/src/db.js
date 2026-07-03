import pg from 'pg';
import { config } from './config.js';

const { Pool } = pg;

// A connection pool is reused across requests instead of opening one connection per request.
export const pool = new Pool({
  connectionString: config.databaseUrl
});

export async function query(text, params) {
  return pool.query(text, params);
}

