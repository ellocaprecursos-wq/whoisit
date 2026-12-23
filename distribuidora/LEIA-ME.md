# Sistema da distribuidora

Estoque com foto, atendimento automático, pedidos, funil de clientes e projeção de novos clientes.
Usa só o Python. Não precisa instalar mais nada, nem pagar licença.

## Abrir no computador (Windows)

1. Instale o Python em https://www.python.org/downloads/ e marque **Add python.exe to PATH**.
2. Para conhecer: dois cliques em `iniciar-exemplo.bat`. Senha: `exemplo123`. Os dados são fictícios.
3. Para usar de verdade: dois cliques em `iniciar.bat`. A senha inicial aparece na janela preta. Troque em **Ajustes**.
4. Deixe a janela preta aberta enquanto usa o sistema.

No Mac ou Linux: `./iniciar.sh` ou `./iniciar.sh --exemplo`.

- Painel da empresa: http://localhost:8000
- Loja do cliente, com busca, carrinho e chat: http://localhost:8000/loja

Para abrir em outro aparelho do mesmo Wi-Fi, abra o Prompt de Comando na pasta e digite `iniciar.bat --rede`.
Depois acesse `http://IP-DO-COMPUTADOR:8000`. Use só em rede de confiança: sem HTTPS, a senha trafega aberta.

## Primeiros passos

1. **Ajustes:** nome, logo, cor, meta de vendas, horário, entrega, pagamento e garantia. O robô usa esses textos.
2. **Produtos e estoque:** cadastre um a um ou importe um CSV do Google Planilhas.
3. Preencha bem **Modelos compatíveis**, separados por vírgula. É por ali que o robô acha a peça certa.

## O que o robô faz

- Entende frases como "tem tela do a12?" e responde com foto, preço e disponibilidade.
- Monta o pedido e deixa como **pendente**. O estoque só baixa quando você confirma.
- Não oferece peça de outro modelo. Se não achar, avisa e registra a procura no Início.
- Passa para uma pessoa quando o cliente digita ATENDENTE ou pergunta algo sem resposta nos Ajustes.
- Entende só texto, uma peça por vez. Não usa inteligência artificial paga.

## Ler o GestãoClick

A tela **GestãoClick** mostra produtos, clientes e vendas da sua conta. É somente leitura: não altera nada lá e não copia
nada para o estoque daqui.

1. É preciso ter a API do GestãoClick, que segundo a ajuda oficial é contratada à parte. Confirme o valor com o suporte.
2. No GestãoClick: Meus aplicativos, API, Credenciais, Nova chave. Se puder, use um usuário só com permissão de visualizar.
3. No sistema, abra **GestãoClick**, cole as duas chaves e clique em **Salvar e testar**.

As chaves ficam guardadas neste computador, na pasta `dados`. Para cortar o acesso, revogue a chave no GestãoClick.

## Ligar ao WhatsApp

O sistema usa a API oficial da Meta. É preciso que ele esteja na internet, com endereço `https://`, ligado o tempo todo.

1. Em https://developers.facebook.com crie um app do tipo Empresa e adicione o produto WhatsApp.
2. Em **Ajustes** do sistema, preencha:
   - ID do número de telefone: na página da API do WhatsApp.
   - Token de acesso: crie um token permanente, de usuário do sistema. O token de teste vence rápido.
   - Chave secreta do app: em Configurações do app, Básico.
   - Palavra de verificação: invente uma.
3. Na Meta, em Webhook, informe `https://seu-endereço/webhook` e a mesma palavra. Assine o campo `messages`.
4. Mande "oi" de outro celular para testar.

**Custo, confirme antes de ativar.** Fontes não oficiais informam que, desde 1º/10/2026, a Meta cobra as respostas de
atendimento acima de 1.000 por mês por número. Não foi possível abrir a página oficial para confirmar:
https://developers.facebook.com/docs/whatsapp/pricing

Cada foto conta como uma mensagem. O **Limite de mensagens por mês**, em Ajustes, faz o robô parar antes de passar do
valor. Ele não bloqueia as respostas que você envia pelo painel e não conta mensagens enviadas fora do sistema.

Só é possível responder livremente até 24 horas após a última mensagem do cliente.

## Colocar na internet

O arquivo `wsgi.py` é a entrada para hospedagens de Python. Em https://www.pythonanywhere.com há plano gratuito, com
limites de espaço, uso e acesso a sites externos. Confirme no site os limites atuais e se `graph.facebook.com` é liberado
no plano gratuito: sem isso, o chat do site funciona, mas o WhatsApp não envia.

Na configuração WSGI do PythonAnywhere, troque `SEUUSUARIO` e use:

    import sys
    sys.path.insert(0, "/home/SEUUSUARIO/distribuidora")
    from wsgi import application

A senha inicial fica em `dados/senha-inicial.txt`.

## Cópia de segurança e dados pessoais

- Tudo fica na pasta `dados`. O sistema guarda ali uma cópia do banco por dia, das últimas 7 aberturas em dias diferentes.
- Baixe a cópia completa em **Ajustes** toda semana e guarde fora do computador. Ela contém dados de clientes e as chaves do WhatsApp e do GestãoClick.
- Para restaurar: feche o sistema e extraia o arquivo dentro da pasta `dados`.
- Excluir um cliente apaga os dados e as conversas dele. Cópias antigas ainda os contêm.

## Limites desta versão

- Uma senha única para a equipe, sem perfis por funcionário.
- Dois preços por produto: normal e atacado por quantidade. Não há tabela por cliente.
- Não emite nota fiscal nem recebe pagamento.

## Testes

    python3 -m unittest discover -s testes
