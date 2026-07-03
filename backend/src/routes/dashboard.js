import express from 'express';
import { query } from '../db.js';
import { requireAuth } from '../middleware/auth.js';

export const dashboardRouter = express.Router();

dashboardRouter.use(requireAuth);

dashboardRouter.get('/stats', async (req, res, next) => {
  try {
    const result = await query(
      `SELECT
         (SELECT COUNT(*)::int FROM documents WHERE user_id = $1) AS document_count,
         (SELECT COALESCE(SUM(file_size), 0)::bigint FROM documents WHERE user_id = $1) AS storage_bytes,
         (SELECT COUNT(*)::int FROM conversations WHERE user_id = $1) AS conversation_count,
         (SELECT COUNT(m.id)::int
          FROM messages m
          JOIN conversations c ON c.id = m.conversation_id
          WHERE c.user_id = $1) AS message_count`,
      [req.user.id]
    );

    const recentDocs = await query(
      `SELECT original_name, file_size, created_at
       FROM documents
       WHERE user_id = $1
       ORDER BY created_at DESC
       LIMIT 5`,
      [req.user.id]
    );

    res.json({ stats: result.rows[0], recentDocuments: recentDocs.rows });
  } catch (error) {
    next(error);
  }
});
