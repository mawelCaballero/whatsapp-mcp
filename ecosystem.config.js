module.exports = {
  apps: [
    {
      name: 'whatsapp-mcp-server',
      cwd: '/home/axtan/git/whatsapp-mcp/whatsapp-mcp-server',
      script: '/home/axtan/git/whatsapp-mcp/venv/bin/python',
      args: 'main.py',
      interpreter: 'none',
      env: {
        PYTHONUNBUFFERED: '1'
      },
      autorestart: true,
      watch: false,
      max_memory_restart: '1G',
      error_file: '/home/axtan/git/whatsapp-mcp/logs/mcp-server-error.log',
      out_file: '/home/axtan/git/whatsapp-mcp/logs/mcp-server-out.log',
      log_date_format: 'YYYY-MM-DD HH:mm:ss Z'
    },
    {
      name: 'whatsapp-agent',
      cwd: '/home/axtan/git/whatsapp-mcp/whatsapp-agent',
      script: '/home/axtan/git/whatsapp-mcp/venv/bin/python',
      args: 'agent.py',
      interpreter: 'none',
      env: {
        PYTHONUNBUFFERED: '1'
      },
      autorestart: true,
      watch: false,
      max_memory_restart: '1G',
      error_file: '/home/axtan/git/whatsapp-mcp/logs/agent-error.log',
      out_file: '/home/axtan/git/whatsapp-mcp/logs/agent-out.log',
      log_date_format: 'YYYY-MM-DD HH:mm:ss Z'
    }
  ]
};
