# Cobertura geográfica em 19/12/2026

21.694 anúncios processados nas 27 UFs. 4.517 com ponto de endereço ou conjunto (20,82%). O piloto de Santa Catarina foi preservado. As demais UFs foram processadas com as bases estaduais do [IBGE CNEFE 2022](https://ftp.ibge.gov.br/Cadastro_Nacional_de_Enderecos_para_Fins_Estatisticos/Censo_Demografico_2022/Arquivos_CNEFE/CSV/UF/). A segunda busca por quadra e lote recuperou 67 referências, incluídas na coluna Conjunto. Cada apartamento conta como um anúncio. A validação geométrica não comprova a posição exata da unidade.

|UF|Total|Com ponto|Cobertura|Endereço|Conjunto|Revisão|Ambíguo|Sem correspondência|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|RJ|8556|2673|31,2%|491|2182|908|1239|3736|
|SP|3468|615|17,7%|292|323|315|775|1763|
|GO|3205|65|2,0%|1|64|3002|16|122|
|RS|1251|367|29,3%|125|242|107|215|562|
|MG|883|193|21,9%|68|125|109|192|389|
|BA|578|58|10,0%|37|21|192|45|283|
|PE|476|87|18,3%|34|53|162|35|192|
|PR|393|90|22,9%|28|62|26|88|189|
|CE|356|46|12,9%|35|11|88|50|172|
|PB|332|66|19,9%|29|37|70|30|166|
|RN|311|35|11,3%|28|7|61|71|144|
|PI|281|17|6,0%|11|6|53|35|176|
|SE|253|17|6,7%|14|3|121|27|88|
|PA|214|9|4,2%|6|3|97|28|80|
|MS|213|44|20,7%|21|23|12|70|87|
|SC|177|74|41,8%|35|39|36|8|59|
|MT|153|7|4,6%|4|3|95|6|45|
|MA|147|6|4,1%|5|1|75|18|48|
|AM|128|15|11,7%|1|14|21|14|78|
|AL|102|12|11,8%|7|5|22|8|60|
|DF|92|0|0,0%|0|0|90|0|2|
|ES|47|10|21,3%|1|9|16|6|15|
|RO|33|7|21,2%|4|3|14|2|10|
|TO|21|0|0,0%|0|0|19|0|2|
|AC|19|3|15,8%|2|1|12|0|4|
|RR|3|1|33,3%|1|0|0|1|1|
|AP|2|0|0,0%|0|0|2|0|0|

A rotina incremental em collector/geocode_batch.py seleciona anúncios ainda sem registro em imovel_geo. Para reavaliar os casos sem ponto, selecionar explicitamente esses registros em uma nova revisão. Manter os pontos existentes e conferir a identidade do endereço antes de qualquer alteração.
