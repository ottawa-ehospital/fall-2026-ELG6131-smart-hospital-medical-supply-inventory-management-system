import fs from 'fs/promises';
import { createReadStream } from 'fs';
import path from 'path';

const SUPPORTED_EXTENSIONS = new Set([
  '.c', '.cpp', '.cs', '.css', '.doc', '.docx', '.go', '.html', '.java',
  '.js', '.json', '.md', '.pdf', '.php', '.pptx', '.py', '.rb', '.sh',
  '.tex', '.ts', '.txt'
]);

function isSupportedFile(filePath) {
  const ext = path.extname(filePath).toLowerCase();
  return SUPPORTED_EXTENSIONS.has(ext);
}

async function collectFiles(rootDir) {
  const results = [];
  const stack = [rootDir];

  while (stack.length) {
    const current = stack.pop();
    const entries = await fs.readdir(current, { withFileTypes: true });
    for (const entry of entries) {
      const fullPath = path.join(current, entry.name);
      if (entry.isDirectory()) {
        stack.push(fullPath);
      } else if (entry.isFile()) {
        if (isSupportedFile(fullPath)) {
          results.push(fullPath);
        } else {
          try {
            const handle = await fs.open(fullPath, 'r');
            await handle.read(Buffer.alloc(128), 0, 128, 0);
            await handle.close();
            results.push(fullPath);
          } catch (err) {
            // ignore binary/unreadable files
          }
        }
      }
    }
  }

  return results;
}

export async function syncVectorStore({
  openai,
  vectorStoreId,
  sourceDirectory,
  skipIfEmpty = true,
}) {
  const absoluteDir = path.resolve(sourceDirectory);
  let files;
  try {
    files = await collectFiles(absoluteDir);
  } catch (err) {
    console.warn(`[FileSync] Unable to read directory ${absoluteDir}:`, err.message);
    return vectorStoreId;
  }

  if (!files.length) {
    if (!skipIfEmpty) {
      console.warn(`[FileSync] No supported files found in ${absoluteDir}`);
    }
    return vectorStoreId;
  }

  let targetVectorStoreId = vectorStoreId;
  if (!targetVectorStoreId) {
    const store = await openai.vectorStores.create({
      name: 'project-knowledge-base',
    });
    targetVectorStoreId = store.id;
    console.info(`[FileSync] Created vector store ${targetVectorStoreId}.`);
  }

  for (const filePath of files) {
    const relative = path.relative(absoluteDir, filePath);
    console.info(`[FileSync] Uploading ${relative}`);
    try {
      const file = await openai.files.create({
        file: createReadStream(filePath),
        purpose: 'assistants',
      });
      await openai.vectorStores.files.create(targetVectorStoreId, {
        file_id: file.id,
      });
      console.info(`[FileSync] Uploaded ${relative} as ${file.id}`);
    } catch (err) {
      console.warn(`[FileSync] Skipping ${relative}: ${err.message}`);
    }
  }

  return targetVectorStoreId;
}
