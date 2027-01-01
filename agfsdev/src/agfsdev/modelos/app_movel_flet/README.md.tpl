# {{NOME}} (aplicativo móvel em Flet)

Aplicativo que se conecta à API criada com `agfsdev.api.criar_app` e mostra a tabela `{{TABELA}}`. Gerado em {{ANO}} por {{EMPRESA}}.

## O que está testado e o que não está

- **Testado:** `cliente_api.py` (a conversa com o servidor), contra uma API de verdade, no computador.
- **Não testado:** as telas de `main.py` em celular, emulador e navegador; a compilação do APK; a publicação na Play Store.

## Passo a passo

1. **Servidor primeiro.** Suba a API (veja `docs/12_banco_rest_fastapi.md` da AGFSDev) com HTTPS na frente.
   Para testar no emulador Android, o computador é `http://10.0.2.2:8000`. Em aparelho real, use o endereço HTTPS do servidor.
2. **Ver no computador.** `pip install -r requirements.txt` e `python main.py`.
3. **Gerar o APK de teste.** `flet build apk`. A documentação do Flet diz que isso pede JDK 17 e Android SDK, e que a ferramenta tenta instalá-los sozinha.
   Confira os requisitos e as opções atuais em https://flet.dev/docs/publish/android/
4. **Instalar no aparelho** e testar login, lista, criar, editar e apagar.
5. **Play Store:** o app precisa ser assinado com um keystore seu (guarde o arquivo em segredo e fora do Git). Use `flet build aab` para o pacote da loja.

## Cuidados

- Use **HTTPS**. O Android recente bloqueia tráfego sem criptografia por padrão.
- A chave de acesso fica só na memória; o usuário digita a cada abertura. Para guardar no aparelho, use o armazenamento seguro do sistema, não um arquivo.
- Uma chave de API única não identifica o usuário. Para um app de várias pessoas, a API precisa de login por usuário.
- Se o seu app usar pacotes Python com código nativo, confirme que existem versões para Android.
- Dados pessoais no celular são tratamento de dados pela LGPD. Peça só o necessário.
