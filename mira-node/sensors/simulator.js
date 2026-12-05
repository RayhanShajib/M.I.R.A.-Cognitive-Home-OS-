// Fake Pico for testing without hardware. Run in a second terminal:
//   node sensors/simulator.js              normal room
//   node sensors/simulator.js --dark       dark room (lamp should turn on)
//   node sensors/simulator.js --no-motion  nobody moves (lamp turns off after 5 minutes)
const args = process.argv.slice(2);
const dark = args.includes('--dark');
const noMotion = args.includes('--no-motion');
const room = args.includes('--room') ? args[args.indexOf('--room') + 1] : 'study';
const base = process.env.URL || 'http://localhost:8000';

async function post(path, body) {
  const res = await fetch(base + path, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  });
  return res.json();
}

console.log(`Simulating "${room}" - press Ctrl+C to stop`);
setInterval(async () => {
  const light = dark ? 8 + Math.random() * 14 : 50 + Math.random() * 30;
  let reply = await post('/sensors/readings', { room, type: 'light', value: Math.round(light * 10) / 10 });
  if (!noMotion && Math.random() < 0.7) reply = await post('/sensors/motion', { room });
  console.log(`light=${light.toFixed(0)}%  lamp=${reply.lamp}`);
}, 3000);
