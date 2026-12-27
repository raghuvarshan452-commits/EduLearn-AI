import { createServer } from 'vite';

async function start() {
  const server = await createServer({
    configFile: './vite.config.ts',
    server: {
      port: 5173,
      host: '127.0.0.1',
    }
  });
  await server.listen();
  server.printUrls();
  console.log('[DevServer] Vite dev server running as daemon.');
}

start().catch((err) => {
  console.error('[DevServer] Failed to start Vite dev server:', err);
  process.exit(1);
});
