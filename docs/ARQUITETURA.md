# Arquitetura 2.0

O site estático publicado no Cloudflare consulta o Supabase via API REST (chave publicável), usando paginação por ID. O banco central possui RLS, catálogo, histórico de alterações e cobertura por UF. A escrita administrativa acontece com Python local e chave secreta fora do frontend; o coletor experimental respeita bloqueios da CAIXA. O modo local IndexedDB preserva os dados privados e a importação manual sem publicar nada. Não há coleta periódica ativa.

Veja detalhes do [modelo e operação](SUPABASE.md).

## Arquitetura da edição local anterior

# Arquitetura

## Estado atual

```mermaid
flowchart LR
    G[GitHub main] --> P[Cloudflare Pages /public]
    P --> B[Navegador web / IndexedDB]
    C[Portal CAIXA] --> L[Coletor Python local]
    L --> I[Navegador local / IndexedDB]
    C -->|CSV manual| B
    I -->|Backup JSON manual| B
```

Frontend sem build; `public/index.html` reúne estilos, interface e lógica. O servidor `collector/server.py` serve o mesmo HTML e fornece API de saúde e jobs locais. Cada importação preserva os registros anteriores e mantém histórico de alterações. Ausência em lista não prova venda. O coletor valida host de origem, limita lote de detalhes a 20 itens, usa requisições sequenciais e interrompe em bloqueios. Documentos são referenciados, não armazenados ou analisados automaticamente.

## Evolução proposta (não implementada)

GitHub → Pages → API de leitura autenticada quando necessário → PostgreSQL/Supabase. Coletor autorizado separado alimenta staging, normaliza CSVs, valida lote por UF, atualiza registros, históricos, fotos e links. Não publicar dados pessoais extraídos de matrículas. RLS para dados de usuário; credenciais de escrita apenas no servidor. Geocodificação com precisão explícita. Monitorar falhas por UF, cobertura e idade dos dados. Nunca desativar imóveis a partir de importação incompleta.
