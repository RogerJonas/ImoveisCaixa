# Changelog

## 2.1.0
- Fila administrativa de enriquecimento criada automaticamente para os imóveis novos e existentes.
- Coletor sequencial com reserva exclusiva, validação de URLs/mime/assinatura de fotos e interrupção em bloqueios.
- Tabela de fotografias e atualização atômica de fotos, dados complementares e links oficiais.
- Galeria navegável, contador de fotos e indicador de cobertura fotográfica; sem armazenamento de arquivos de imagem ou PDF.
- Piloto controlado; coleta periódica não ativada.

## 2.0.0
- Projeto Supabase dedicado, esquema SQL com RLS, catálogo central e histórico automático.
- Consulta pública paginada no frontend e seleção explícita entre catálogo nacional e local.
- Importador administrativo de CSV, coleta experimental e publicação seletiva de dados enriquecidos.
- Favoritos e notas permanecem locais; nenhum dado de demonstração ou PDF é gravado no banco.

## 1.0.1
- Separação de frontend estático e coletor local.
- Mensagens específicas para edição hospedada sem API Python.
- Documentação, exclusões Git e cabeçalhos de segurança básicos.

## 1.0.0
- Catálogo, filtros, CSV, comparador, favoritos, histórico, simulador e backup.
- Coletor local experimental.
