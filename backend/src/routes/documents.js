import fs from 'fs';
import FormData from 'form-data';
import axios from 'axios';
import express from 'express';
import { config } from '../config.js';
import { query } from '../db.js';
import { requireAuth } from '../middleware/auth.js';
import { upload } from '../middleware/upload.js';

export const documentsRouter = express.Router();

documentsRouter.use(requireAuth);

documentsRouter.get('/', async (req, res, next) => {
  try {
    const result = await query(
      `SELECT id, original_name, mime_type, file_size, status, created_at
       FROM documents
       WHERE user_id = $1
       ORDER BY created_at DESC`,
      [req.user.id]
    );

    res.json({ documents: result.rows });
  } catch (error) {
    next(error);
  }
});

documentsRouter.post('/upload', upload.single('file'), async (req, res, next) => {
  try {
    if (!req.file) {
      return res.status(400).json({ message: 'A file is required' });
    }

    const form = new FormData();
    form.append('file', fs.createReadStream(req.file.path), req.file.originalname);

    // The Python service owns format-specific parsing so the Node API stays focused on HTTP and persistence.
    const extraction = await axios.post(`${config.pythonServiceUrl}/extract`, form, {
      headers: form.getHeaders(),
      maxBodyLength: Infinity
    });

    const result = await query(
      `INSERT INTO documents
       (user_id, original_name, stored_name, mime_type, file_size, extracted_text, excel_metadata, status)
       VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
       RETURNING id, original_name, mime_type, file_size, status, created_at`,
      [
        req.user.id,
        req.file.originalname,
        req.file.filename,
        req.file.mimetype,
        req.file.size,
        extraction.data.text || '',
        extraction.data.excelMetadata || null,
        'processed'
      ]
    );

    res.status(201).json({ document: result.rows[0] });
  } catch (error) {
    next(error);
  }
});

documentsRouter.get('/:id', async (req, res, next) => {
  try {
    const result = await query(
      `SELECT id, original_name, mime_type, file_size, status, created_at, excel_metadata, LEFT(extracted_text, 5000) AS preview
       FROM documents
       WHERE id = $1 AND user_id = $2`,
      [req.params.id, req.user.id]
    );

    if (result.rowCount === 0) {
      return res.status(404).json({ message: 'Document not found' });
    }

    res.json({ document: result.rows[0] });
  } catch (error) {
    next(error);
  }
});

documentsRouter.delete('/:id', async (req, res, next) => {
  try {
    const existing = await query(
      'SELECT stored_name FROM documents WHERE id = $1 AND user_id = $2',
      [req.params.id, req.user.id]
    );

    if (existing.rowCount === 0) {
      return res.status(404).json({ message: 'Document not found' });
    }

    await query('DELETE FROM documents WHERE id = $1 AND user_id = $2', [req.params.id, req.user.id]);
    res.status(204).send();
  } catch (error) {
    next(error);
  }
});
