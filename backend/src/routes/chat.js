import axios from 'axios';
import express from 'express';
import { config } from '../config.js';
import { query } from '../db.js';
import { requireAuth } from '../middleware/auth.js';

export const chatRouter = express.Router();

chatRouter.use(requireAuth);

chatRouter.get('/conversations', async (req, res, next) => {
  try {
    const result = await query(
      `SELECT id, title, created_at, updated_at
       FROM conversations
       WHERE user_id = $1
       ORDER BY updated_at DESC`,
      [req.user.id]
    );

    res.json({ conversations: result.rows });
  } catch (error) {
    next(error);
  }
});

chatRouter.get('/conversations/:id/messages', async (req, res, next) => {
  try {
    const ownership = await query('SELECT id FROM conversations WHERE id = $1 AND user_id = $2', [
      req.params.id,
      req.user.id
    ]);

    if (ownership.rowCount === 0) {
      return res.status(404).json({ message: 'Conversation not found' });
    }

    const result = await query(
      `SELECT id, role, content, created_at
       FROM messages
       WHERE conversation_id = $1
       ORDER BY created_at ASC`,
      [req.params.id]
    );

    res.json({ messages: result.rows });
  } catch (error) {
    next(error);
  }
});

chatRouter.post('/chat', async (req, res, next) => {
  try {
    const { question, conversationId, documentId } = req.body;

    if (!question) {
      return res.status(400).json({ message: 'Question is required' });
    }

    let activeConversationId = conversationId;

    if (activeConversationId) {
      const existing = await query('SELECT id FROM conversations WHERE id = $1 AND user_id = $2', [
        activeConversationId,
        req.user.id
      ]);

      if (existing.rowCount === 0) {
        return res.status(404).json({ message: 'Conversation not found' });
      }
    } else {
      const created = await query(
        `INSERT INTO conversations (user_id, title)
         VALUES ($1, $2)
         RETURNING id`,
        [req.user.id, question.slice(0, 80)]
      );
      activeConversationId = created.rows[0].id;
    }

    const docs = documentId
      ? await query(
          `SELECT id, original_name, mime_type, extracted_text, excel_metadata
           FROM documents
           WHERE id = $1 AND user_id = $2 AND status = 'processed'`,
          [documentId, req.user.id]
        )
      : await query(
          `SELECT id, original_name, mime_type, extracted_text, excel_metadata
           FROM documents
           WHERE user_id = $1 AND status = 'processed'
           ORDER BY created_at DESC`,
          [req.user.id]
        );

    if (documentId && docs.rowCount === 0) {
      return res.status(404).json({ message: 'Selected document not found' });
    }

    const history = await query(
      `SELECT role, content
       FROM messages
       WHERE conversation_id = $1
       ORDER BY created_at ASC
       LIMIT 20`,
      [activeConversationId]
    );

    await query('INSERT INTO messages (conversation_id, role, content) VALUES ($1, $2, $3)', [
      activeConversationId,
      'user',
      question
    ]);

    // The AI service receives only documents owned by the authenticated user.
    const aiResponse = await axios.post(`${config.pythonServiceUrl}/chat`, {
      question,
      documents: docs.rows,
      history: history.rows
    });

    await query('INSERT INTO messages (conversation_id, role, content) VALUES ($1, $2, $3)', [
      activeConversationId,
      'assistant',
      aiResponse.data.answer
    ]);

    await query('UPDATE conversations SET updated_at = NOW() WHERE id = $1', [activeConversationId]);

    res.json({
      conversationId: activeConversationId,
      answer: aiResponse.data.answer,
      sources: aiResponse.data.sources || []
    });
  } catch (error) {
    next(error);
  }
});
