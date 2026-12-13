(()=> {
  const token = document.querySelector('meta[name="csrf-token"]')?.content || '';
  // Direct PHP endpoint keeps the app functional even when mod_rewrite is unavailable.
  const api = route => '/api.php?route=' + encodeURIComponent(route);
  const note = (el, message, bad = false) => {
    if (!el) return;
    el.textContent = message;
    el.classList.toggle('is-error', bad);
    el.classList.toggle('is-success', !bad);
  };

  // Never assume that the server returned JSON: PHP/Apache errors are often HTML.
  async function readJson(response) {
    const body = await response.text();
    try {
      return JSON.parse(body);
    } catch {
      const type = response.headers.get('content-type') || 'inconnu';
      throw new Error(
        `Réponse serveur invalide (HTTP ${response.status}, ${type}). Le serveur a renvoyé du HTML au lieu du JSON. Vérifie le routage PHP (router.php ou mod_rewrite).`
      );
    }
  }

  document.querySelectorAll('form[data-api-form]').forEach(form => {
    form.addEventListener('submit', async event => {
      event.preventDefault();
      const button = form.querySelector('button[type="submit"]');
      const message = form.querySelector('.form-message');
      if (button) button.disabled = true;
      note(message, 'En cours…');

      try {
        const response = await fetch(form.action, {
          method: (form.dataset.method || form.method || 'POST').toUpperCase(),
          headers: {
            'Content-Type': 'application/json',
            'X-CSRF-Token': token,
            'Accept': 'application/json'
          },
          credentials: 'same-origin',
          body: JSON.stringify(Object.fromEntries(new FormData(form).entries()))
        });
        const data = await readJson(response);
        if (!response.ok || !data.ok) {
          throw new Error(data.message || `Erreur serveur (HTTP ${response.status}).`);
        }
        note(message, data.message || 'Enregistré.');
        const destination = form.dataset.redirect || data.redirect;
        if (destination) window.location.assign(destination);
      } catch (error) {
        note(message, error.message || 'Impossible de contacter le serveur.', true);
      } finally {
        if (button) button.disabled = false;
      }
    });
  });

  const select = document.getElementById('model-select');
  if (select) {
    select.addEventListener('change', async () => {
      const status = document.getElementById('chat-status');
      try {
        const meResponse = await fetch(api('auth/me'), {
          headers: { 'Accept': 'application/json' },
          credentials: 'same-origin'
        });
        const me = await readJson(meResponse);
        if (!meResponse.ok || !me.ok) throw new Error(me.message || 'Session expirée.');

        const response = await fetch(api('account/settings'), {
          method: 'PATCH',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRF-Token': token,
            'Accept': 'application/json'
          },
          credentials: 'same-origin',
          body: JSON.stringify({
            username: me.user.username,
            email: me.user.email,
            preferred_model: select.value
          })
        });
        const data = await readJson(response);
        if (!response.ok || !data.ok) throw new Error(data.message || 'Échec de l’enregistrement.');
        if (status) status.textContent = 'Modèle par défaut mis à jour.';
      } catch (error) {
        if (status) status.textContent = error.message || 'Erreur réseau.';
      }
    });
  }

  const chat = document.getElementById('chat-form');
  if (chat) {
    const input = document.getElementById('prompt');
    const messages = document.getElementById('messages');
    const welcome = document.getElementById('welcome');
    const status = document.getElementById('chat-status');

    input.addEventListener('input', () => {
      input.style.height = 'auto';
      input.style.height = Math.min(input.scrollHeight, 180) + 'px';
    });

    chat.addEventListener('submit', async event => {
      event.preventDefault();
      const message = input.value.trim();
      if (!message) return;

      welcome?.classList.add('is-hidden');
      const userMessage = document.createElement('div');
      userMessage.className = 'message user-message';
      const userText = document.createElement('p');
      userText.textContent = message;
      userMessage.appendChild(userText);
      messages.appendChild(userMessage);

      input.value = '';
      input.style.height = 'auto';
      status.textContent = 'Connexion au moteur…';

      try {
        const response = await fetch(api('chat'), {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRF-Token': token,
            'Accept': 'application/json'
          },
          credentials: 'same-origin',
          body: JSON.stringify({ message, model: select?.value || '' })
        });
        const data = await readJson(response);
        if (!response.ok || !data.ok) {
          throw new Error(data.message || data.error || `Erreur du moteur (HTTP ${response.status}).`);
        }

        const assistantMessage = document.createElement('div');
        assistantMessage.className = 'message assistant-message';
        const answer = document.createElement('p');
        answer.textContent = data.message || 'Le moteur n’a pas répondu.';
        assistantMessage.appendChild(answer);
        messages.appendChild(assistantMessage);

        status.textContent = 'Réponse de Seria reçue · ' + (data.model || select?.value || 'modèle');
      } catch (error) {
        status.textContent = error.message || 'Impossible de contacter MindCode.';
      }
      messages.scrollTop = messages.scrollHeight;
    });
  }
})();