(()=> {
  const token = document.querySelector('meta[name="csrf-token"]')?.content || '';
  const authenticated = document.body.dataset.authenticated === 'true';
  const themeSelects = [...document.querySelectorAll('#theme-select')];
  let currentTheme = 'light';
  const applyTheme = value => {
    const allowed = ['light', 'dark-gray', 'midnight'];
    const theme = allowed.includes(value) ? value : 'light';
    currentTheme = theme;
    if (theme === 'light') document.documentElement.removeAttribute('data-theme');
    else document.documentElement.dataset.theme = theme;
    themeSelects.forEach(select => { select.value = theme; });
    try { localStorage.setItem('mindcode-theme', theme); } catch {}
  };
  let savedTheme = 'light';
  try { savedTheme = localStorage.getItem('mindcode-theme') || 'light'; } catch {}
  applyTheme(savedTheme);
  themeSelects.forEach(select => select.addEventListener('change', () => {
    applyTheme(select.value);
    if (authenticated) persistPreferencePatch({theme: currentTheme});
  }));

  const landingPhrases = [
    'Un petit projet étudiant qui explore ce que peut devenir un assistant IA, une étape après l’autre.',
    'Une interface, des idées et beaucoup d’expérimentations : MindCode se construit progressivement.',
    'Pas une grande structure : simplement un projet personnel pour apprendre en construisant.',
    'Chaque fonctionnalité commence par une idée, puis passe par des essais, des erreurs et des améliorations.'
  ];
  const landingPhrase = document.getElementById('landing-phrase');
  if (landingPhrase) landingPhrase.textContent = landingPhrases[Math.floor(Math.random() * landingPhrases.length)];

  const preferenceDefaults = {enterSend:true,showTokenUsage:true,confirmDelete:true,reducedMotion:false,density:'comfortable'};
  let uiPreferences = {...preferenceDefaults};
  try {
    const saved = JSON.parse(localStorage.getItem('mindcode-ui-preferences') || '{}');
    uiPreferences = {...preferenceDefaults, ...saved};
  } catch {}
  const preferenceIds = {
    enterSend:'pref-enter-send', showTokenUsage:'pref-token-usage',
    confirmDelete:'pref-confirm-delete', reducedMotion:'pref-reduced-motion', density:'pref-density'
  };
  function applyUiPreferences() {
    document.documentElement.dataset.reducedMotion = uiPreferences.reducedMotion ? 'true' : 'false';
    document.documentElement.dataset.density = uiPreferences.density === 'compact' ? 'compact' : 'comfortable';
    const tokenButton = document.getElementById('token-usage');
    if (tokenButton && !uiPreferences.showTokenUsage) tokenButton.hidden = true;
  }
  Object.entries(preferenceIds).forEach(([key,id]) => {
    const field = document.getElementById(id);
    if (field) field.type === 'checkbox' ? field.checked = !!uiPreferences[key] : field.value = uiPreferences[key];
  });
  applyUiPreferences();
  document.getElementById('save-interface-preferences')?.addEventListener('click', async () => {
    Object.entries(preferenceIds).forEach(([key,id]) => {
      const field = document.getElementById(id);
      if (field) uiPreferences[key] = field.type === 'checkbox' ? field.checked : field.value;
    });
    try { localStorage.setItem('mindcode-ui-preferences', JSON.stringify(uiPreferences)); } catch {}
    applyUiPreferences();
    if (authenticated) {
      try {
        await apiRequest('preferences', {method:'PATCH', body:JSON.stringify(uiPreferences)});
        note(document.getElementById('interface-preferences-status'), 'Préférences enregistrées sur ton compte MindCode.');
      } catch (error) {
        note(document.getElementById('interface-preferences-status'), 'Synchronisation impossible : ' + error.message, true);
      }
    } else {
      note(document.getElementById('interface-preferences-status'), 'Préférences enregistrées dans ce navigateur.');
    }
  });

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
          if (data.redirect) { window.location.assign(data.redirect); return; }
          throw new Error(data.message || `Erreur serveur (HTTP ${response.status}).`);
        }
        note(message, data.message || 'Enregistré.');
        const destination = data.redirect || form.dataset.redirect;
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


  const historyList = document.getElementById('conversation-list');
  const profileForm = document.getElementById('profile-form');
  const chat = document.getElementById('chat-form');
  let activeConversationId = null;
  const tokenUsageButton = document.getElementById('token-usage');

  async function apiRequest(route, options = {}) {
    const response = await fetch(api(route), {
      credentials: 'same-origin',
      headers: { 'Accept': 'application/json', ...(options.body ? {'Content-Type':'application/json','X-CSRF-Token':token} : {}), ...(options.headers || {}) },
      ...options
    });
    const data = await readJson(response);
    if (!response.ok || !data.ok) throw new Error(data.message || data.error || 'Une erreur est survenue.');
    return data;
  }

  async function persistPreferencePatch(patch) {
    try {
      const data = await apiRequest('preferences', {method:'PATCH', body:JSON.stringify(patch)});
      if (data.preferences) uiPreferences = {...uiPreferences, ...data.preferences};
    } catch (error) {
      console.warn('MindCode: préférences non synchronisées.', error);
    }
  }

  async function loadServerPreferences() {
    if (!authenticated) return;
    try {
      const data = await apiRequest('preferences');
      const preferences = data.preferences || {};
      uiPreferences = {...uiPreferences, ...preferences};
      if (preferences.theme) applyTheme(preferences.theme);
      Object.entries(preferenceIds).forEach(([key,id]) => {
        const field = document.getElementById(id);
        if (field) field.type === 'checkbox' ? field.checked = !!uiPreferences[key] : field.value = uiPreferences[key];
      });
      try { localStorage.setItem('mindcode-ui-preferences', JSON.stringify(uiPreferences)); } catch {}
      applyUiPreferences();
    } catch (error) {
      console.warn('MindCode: chargement des préférences du compte impossible.', error);
    }
  }
  loadServerPreferences();

  async function refreshTokenUsage() {
    if (!tokenUsageButton) return;
    try {
      const data = await apiRequest('usage/stats');
      const usage = data.usage || {};
      const total = Number(usage.total_tokens || 0);
      const prompt = Number(usage.prompt_tokens || 0);
      const completion = Number(usage.completion_tokens || 0);
      tokenUsageButton.textContent = 'Total : ' + total.toLocaleString('fr-FR') + ' tokens';
      tokenUsageButton.title = 'Consommation cumulée du compte · ' +
        prompt.toLocaleString('fr-FR') + ' tokens en entrée · ' +
        completion.toLocaleString('fr-FR') + ' tokens en sortie · ' +
        Number(usage.requests || 0).toLocaleString('fr-FR') + ' requêtes';
      tokenUsageButton.hidden = !uiPreferences.showTokenUsage;
    } catch (error) {
      tokenUsageButton.textContent = 'Tokens indisponibles';
      tokenUsageButton.title = error.message || 'Statistiques indisponibles.';
      tokenUsageButton.hidden = !uiPreferences.showTokenUsage;
    }
  }

  async function refreshHistory() {
    if (!historyList) return;
    try {
      const data = await apiRequest('conversations');
      historyList.replaceChildren();
      if (!data.conversations.length) {
        const empty = document.createElement('p'); empty.className='history-empty'; empty.textContent='Aucune discussion pour le moment.'; historyList.appendChild(empty); return;
      }
      data.conversations.forEach(item => {
        const row=document.createElement('div');row.className='history-row'+(Number(item.id)===Number(activeConversationId)?' is-active':'');
        const open=document.createElement('button');open.type='button';open.className='history-open';open.dataset.openConversation=item.id;open.textContent=item.title;
        const actions=document.createElement('div');actions.className='history-actions';
        const rename=document.createElement('button');rename.type='button';rename.className='history-action';rename.dataset.renameConversation=item.id;rename.title='Renommer';rename.textContent='✎';
        const remove=document.createElement('button');remove.type='button';remove.className='history-action';remove.dataset.deleteConversation=item.id;remove.title='Supprimer';remove.textContent='×';
        actions.append(rename,remove);row.append(open,actions);historyList.appendChild(row);
      });
    } catch (error) {
      historyList.textContent='Historique indisponible.';
    }
  }

  if (profileForm) {
    (async () => {
      try {
        const data=await apiRequest('profile');
        Object.entries(data.profile || {}).forEach(([key,value]) => {
          const field=profileForm.elements.namedItem(key); if(field) field.value=value ?? '';
        });
      } catch(error) { note(profileForm.querySelector('.form-message'),error.message,true); }
    })();
    profileForm.addEventListener('submit',async event=>{
      event.preventDefault();const button=profileForm.querySelector('button[type="submit"]');const message=profileForm.querySelector('.form-message');if(button)button.disabled=true;note(message,'Enregistrement…');
      try {
        const payload=Object.fromEntries(new FormData(profileForm).entries());
        const data=await apiRequest('profile',{method:'PATCH',body:JSON.stringify(payload)});
        note(message,data.message || 'Profil enregistré.');
      } catch(error) { note(message,error.message,true); }
      finally { if(button)button.disabled=false; }
    });
  }

  historyList?.addEventListener('click',async event=>{
    const open=event.target.closest('[data-open-conversation]');
    const rename=event.target.closest('[data-rename-conversation]');
    const remove=event.target.closest('[data-delete-conversation]');
    if(rename){const id=rename.dataset.renameConversation;const current=rename.closest('.history-row')?.querySelector('.history-open')?.textContent||'';const title=window.prompt('Nouveau titre de la discussion :',current);if(title===null||!title.trim())return;try{await apiRequest('conversations/'+id,{method:'PATCH',body:JSON.stringify({title:title.trim()})});await refreshHistory();}catch(error){window.alert(error.message);}return;}
    if(remove){const id=remove.dataset.deleteConversation;if(uiPreferences.confirmDelete && !window.confirm('Supprimer définitivement cette discussion et ses messages ?'))return;try{await apiRequest('conversations/'+id,{method:'DELETE',body:JSON.stringify({})});if(Number(activeConversationId)===Number(id)){activeConversationId=null;document.getElementById('messages')?.replaceChildren();document.getElementById('welcome')?.classList.remove('is-hidden');}await refreshHistory();}catch(error){window.alert(error.message);}return;}
    if(open){const id=open.dataset.openConversation;try{const data=await apiRequest('conversations/'+id);activeConversationId=Number(id);const messages=document.getElementById('messages');const welcome=document.getElementById('welcome');messages.replaceChildren();welcome?.classList.add('is-hidden');data.messages.forEach(item=>{const el=document.createElement('div');el.className='message '+(item.role==='user'?'user-message':'assistant-message');const p=document.createElement('p');p.textContent=item.content;el.appendChild(p);messages.appendChild(el);});messages.scrollTop=messages.scrollHeight;await refreshHistory();}catch(error){window.alert(error.message);}}
  });

  document.getElementById('new-chat-button')?.addEventListener('click',event=>{
    event.preventDefault();activeConversationId=null;document.getElementById('messages')?.replaceChildren();document.getElementById('welcome')?.classList.remove('is-hidden');const input=document.getElementById('prompt');if(input)input.focus();refreshHistory();
  });
  if(historyList) refreshHistory();
  if(tokenUsageButton) refreshTokenUsage();

  if (chat) {
    const input=document.getElementById('prompt'),messages=document.getElementById('messages'),welcome=document.getElementById('welcome'),status=document.getElementById('chat-status');
    input.addEventListener('input',()=>{input.style.height='auto';input.style.height=Math.min(input.scrollHeight,180)+'px';});
    input.addEventListener('keydown', event => {
      if (event.key === 'Enter' && !event.shiftKey && uiPreferences.enterSend) {
        event.preventDefault();
        chat.requestSubmit();
      }
    });
    chat.addEventListener('submit',async event=>{
      event.preventDefault();const message=input.value.trim();if(!message)return;
      welcome?.classList.add('is-hidden');
      const userMessage=document.createElement('div');userMessage.className='message user-message';const userText=document.createElement('p');userText.textContent=message;userMessage.appendChild(userText);messages.appendChild(userMessage);
      input.value='';input.style.height='auto';status.textContent='Enregistrement et connexion au moteur…';
      const send=chat.querySelector('.send-button');if(send)send.disabled=true;
      try{
        const payload={message,model:select?.value||''};if(activeConversationId)payload.conversation_id=activeConversationId;
        const data=await apiRequest('chat',{method:'POST',body:JSON.stringify(payload)});
        activeConversationId=Number(data.conversation_id);
        if (tokenUsageButton) {
          const usage = data.usage || {};
          const replyTotal = Number(usage.total_tokens ?? ((Number(usage.prompt_tokens || usage.input_tokens || 0)) + (Number(usage.completion_tokens || usage.output_tokens || 0))));
          const accountTotal = Number(data.account_usage?.total_tokens || 0);
          tokenUsageButton.hidden = !uiPreferences.showTokenUsage;
          if (Number.isFinite(replyTotal) && replyTotal > 0) {
            tokenUsageButton.textContent = 'Réponse : ' + replyTotal.toLocaleString('fr-FR') +
              ' · Total : ' + accountTotal.toLocaleString('fr-FR');
            tokenUsageButton.title = 'Cette réponse : ' + replyTotal.toLocaleString('fr-FR') +
              ' tokens · Consommation cumulée du compte : ' + accountTotal.toLocaleString('fr-FR') +
              ' tokens. Le total est calculé à partir des statistiques réellement renvoyées par le moteur.';
          } else {
            tokenUsageButton.textContent = 'Tokens n/d';
            tokenUsageButton.title = 'Seria n’a pas fourni de statistiques pour cette réponse. Aucune estimation n’est ajoutée au total.';
          }
        }
        const assistantMessage=document.createElement('div');assistantMessage.className='message assistant-message';const answer=document.createElement('p');answer.textContent=data.message||'Le moteur n’a pas répondu.';assistantMessage.appendChild(answer);messages.appendChild(assistantMessage);
        status.textContent='Réponse de Seria reçue · '+(data.model||select?.value||'modèle')+' · historique sauvegardé sur MindCode';
        await refreshHistory();
      }catch(error){status.textContent=error.message||'Impossible de contacter MindCode.';await refreshHistory();}
      finally{if(send)send.disabled=false;messages.scrollTop=messages.scrollHeight;}
    });
  }
})();