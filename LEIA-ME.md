# Robô de dicas das 8h - Tem Encaixe
Manda 1 e-mail por dia (segunda a sábado, perto das 8h de Brasília) para as contas ativas ou em teste.
- Mensagens: mensagens.json (20, em rodízio; a 1 sai em 22/12/2026).
- Não receber: ids de conta em excluir_contas.txt; e-mails em nao_enviar.txt (quem responder SAIR).
- Teste: Actions > Dica das 8h > Run workflow > preencha "teste_para" (manda só para esse e-mail).
- Segredos (Settings > Secrets > Actions): FIREBASE_SA (conta de serviço só leitura), GMAIL_USER, GMAIL_APP_PASS.
- Se falhar: a mensagem do erro já diz o que fazer.
