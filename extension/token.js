// The page where the Whatnot token is entered: the toolbar button's pop-up, and the extension's options.
const $ = (s) => document.querySelector(s), ask = (what, args) => chrome.runtime.sendMessage({ what, args });
const SAID = { token: () => 'Token refused', scope: (d) => `Missing permission: ${d || 'read:orders, read:shows'}`, busy: () => 'Whatnot is busy', net: () => 'Whatnot unreachable' };
async function show() { const has = (await ask('has')).value; $('#have').hidden = !has; $('#enter').hidden = has; $(has ? '#remove' : '#token').focus(); }
$('#form').addEventListener('submit', async (e) => {
  e.preventDefault(); if ($('#enter').hidden) return;
  $('#save').disabled = true; $('#said').textContent = '';
  const got = await ask('save', { token: $('#token').value });
  $('#save').disabled = false;
  if (got.ok) { $('#token').value = ''; show(); } else { $('#said').textContent = SAID[got.error](got.detail); $('#token').focus(); }
});
$('#remove').addEventListener('click', async () => { await ask('remove'); show(); });
show();
