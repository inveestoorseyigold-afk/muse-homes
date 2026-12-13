// Localhost and private-LAN previews use FastAPI on port 8000.
// Public deployments should proxy /api/v1 on the same HTTPS origin.
(() => {
  const host = window.location.hostname;
  const octets = host.split('.').map(Number);
  const privateIPv4 = octets.length === 4 && octets.every(n => Number.isInteger(n) && n >= 0 && n <= 255) && (
    octets[0] === 10 ||
    (octets[0] === 172 && octets[1] >= 16 && octets[1] <= 31) ||
    (octets[0] === 192 && octets[1] === 168)
  );
  const localHost = host === 'localhost' || host === '127.0.0.1' || privateIPv4 || host.endsWith('.local');
  window.MUSE_API_BASE = window.MUSE_API_BASE || (
    localHost ? `${window.location.protocol}//${host}:8000/api/v1` : '/api/v1'
  );
})();
