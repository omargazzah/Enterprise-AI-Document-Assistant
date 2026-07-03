import jwt from 'jsonwebtoken';
import { config } from '../config.js';
import { query } from '../db.js';

// Auth middleware validates JWTs and attaches the current user to req.user.
export async function requireAuth(req, res, next) {
  try {
    const header = req.headers.authorization || '';
    const token = header.startsWith('Bearer ') ? header.slice(7) : null;

    if (!token) {
      return res.status(401).json({ message: 'Missing authorization token' });
    }

    const payload = jwt.verify(token, config.jwtSecret);
    const result = await query('SELECT id, name, email, created_at FROM users WHERE id = $1', [payload.userId]);

    if (result.rowCount === 0) {
      return res.status(401).json({ message: 'User no longer exists' });
    }

    req.user = result.rows[0];
    next();
  } catch (error) {
    return res.status(401).json({ message: 'Invalid or expired token' });
  }
}

