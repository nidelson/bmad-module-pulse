# Changelog

## [0.9.8](https://github.com/nidelson/bmad-module-pulse/compare/v0.9.7...v0.9.8) (2026-12-10)


### Features

* **ledger:** measure stories in a ledger that loses nothing ([#130](https://github.com/nidelson/bmad-module-pulse/issues/130)) ([b06069a](https://github.com/nidelson/bmad-module-pulse/commit/b06069ad1ac971f10326a6ca4002c4a7d9082796))


### Continuous Integration

* run the tests under skills/ too ([#132](https://github.com/nidelson/bmad-module-pulse/issues/132)) ([66870d4](https://github.com/nidelson/bmad-module-pulse/commit/66870d4d1864cd27f1fa317f2446b992368d9c6a))

## [0.9.7](https://github.com/nidelson/bmad-module-pulse/compare/v0.9.6...v0.9.7) (2026-09-12)


### Bug Fixes

* **loop-plugin:** resolve identity from state.json and scope the write to pulse_metrics ([#127](https://github.com/nidelson/bmad-module-pulse/issues/127)) ([93a0552](https://github.com/nidelson/bmad-module-pulse/commit/93a05527244c1c22faf09400d8e50f633aa6e471))


### Documentation

* **rfc:** storage-agnostic metrics — frontmatter as source of truth ([#126](https://github.com/nidelson/bmad-module-pulse/issues/126)) ([daff36a](https://github.com/nidelson/bmad-module-pulse/commit/daff36a4d84e9f584036d06e055cbe2cd443a69e))

## [0.9.6](https://github.com/nidelson/bmad-module-pulse/compare/v0.9.5...v0.9.6) (2026-09-11)


### Features

* **dashboard:** core aggregations — predictability, h/BCP, leverage ([#111](https://github.com/nidelson/bmad-module-pulse/issues/111)) ([#116](https://github.com/nidelson/bmad-module-pulse/issues/116)) ([59491ce](https://github.com/nidelson/bmad-module-pulse/commit/59491cee962a7b95b77d7ded8c90e49de5c79fcc))
* **dashboard:** deterministic statistical core for the arithmetic ([#111](https://github.com/nidelson/bmad-module-pulse/issues/111)) ([#114](https://github.com/nidelson/bmad-module-pulse/issues/114)) ([7785954](https://github.com/nidelson/bmad-module-pulse/commit/7785954caa282c821fb0cceac7829a085f733bd1))
* **dashboard:** forecast and drift detection ([#111](https://github.com/nidelson/bmad-module-pulse/issues/111)) ([#118](https://github.com/nidelson/bmad-module-pulse/issues/118)) ([50b0119](https://github.com/nidelson/bmad-module-pulse/commit/50b0119cef16e74634e7d850617d1a62ceee82de))
* **dashboard:** process health — first-pass, cycles, halts ([#111](https://github.com/nidelson/bmad-module-pulse/issues/111)) ([#117](https://github.com/nidelson/bmad-module-pulse/issues/117)) ([bbcb0db](https://github.com/nidelson/bmad-module-pulse/commit/bbcb0dbdce2e76e2a037018d01066f8cd530f016))
* **dashboard:** single entry point; workflow calls the script ([#111](https://github.com/nidelson/bmad-module-pulse/issues/111)) ([#119](https://github.com/nidelson/bmad-module-pulse/issues/119)) ([d2c70ae](https://github.com/nidelson/bmad-module-pulse/commit/d2c70aeb1f132ee036111a9eddfd12f9ec49e0b1))


### Bug Fixes

* **loop-plugin:** move the closing hook from post_story to post_commit ([#123](https://github.com/nidelson/bmad-module-pulse/issues/123)) ([cdb9dd0](https://github.com/nidelson/bmad-module-pulse/commit/cdb9dd0c0064ef7d37c2f26b21a55e5796eb0cdd)), closes [#112](https://github.com/nidelson/bmad-module-pulse/issues/112)
* **setup:** warn on update that setup must be re-run ([#125](https://github.com/nidelson/bmad-module-pulse/issues/125)) ([87b0596](https://github.com/nidelson/bmad-module-pulse/commit/87b0596e4f0a6f20f985bd803ea514a72a827a23))

## [0.9.5](https://github.com/nidelson/bmad-module-pulse/compare/v0.9.4...v0.9.5) (2026-09-07)


### Documentation

* **pulse:** add RFC for token telemetry adapter ([#50](https://github.com/nidelson/bmad-module-pulse/issues/50)) ([f408dc8](https://github.com/nidelson/bmad-module-pulse/commit/f408dc833313c09da41e4ab9debd395e79914688))

## [0.9.4](https://github.com/nidelson/bmad-module-pulse/compare/v0.9.3...v0.9.4) (2026-09-07)


### Bug Fixes

* **setup:** close the measurement after review, not at the end of dev ([#109](https://github.com/nidelson/bmad-module-pulse/issues/109)) ([df9ee37](https://github.com/nidelson/bmad-module-pulse/commit/df9ee374e6f47d3a5405b93c6015998a06914f64))

## [0.9.3](https://github.com/nidelson/bmad-module-pulse/compare/v0.9.2...v0.9.3) (2026-09-07)


### Features

* **agent:** rename the persona to Max, masculine, with a set-square icon ([#107](https://github.com/nidelson/bmad-module-pulse/issues/107)) ([85c36d5](https://github.com/nidelson/bmad-module-pulse/commit/85c36d5cab5c1bb23a597796d67409571c7cbe28))
* **setup:** measure the unattended route (bmad-build-auto) ([#108](https://github.com/nidelson/bmad-module-pulse/issues/108)) ([f370c37](https://github.com/nidelson/bmad-module-pulse/commit/f370c378435c5192b689a6ccde1dcebd0621008d))


### Documentation

* **setup:** add harness as a first-class dev category ([#105](https://github.com/nidelson/bmad-module-pulse/issues/105)) ([ef2de7b](https://github.com/nidelson/bmad-module-pulse/commit/ef2de7b8db42f2ae30515bd3d79a107773f41069))

## [0.9.2](https://github.com/nidelson/bmad-module-pulse/compare/v0.9.1...v0.9.2) (2026-08-16)


### Bug Fixes

* **templates:** add one-shot route to skip guard ([#104](https://github.com/nidelson/bmad-module-pulse/issues/104)) ([152fbba](https://github.com/nidelson/bmad-module-pulse/commit/152fbbafcece86ec969cd0d12f87ca631745c9e3))
* **templates:** remove invalid placeholder and widen skip guard in bmad-build hooks ([#102](https://github.com/nidelson/bmad-module-pulse/issues/102)) ([8bc2689](https://github.com/nidelson/bmad-module-pulse/commit/8bc268991f6ba16827c133001effcf8879ab5055))

## [0.9.1](https://github.com/nidelson/bmad-module-pulse/compare/v0.9.0...v0.9.1) (2026-08-09)


### Bug Fixes

* **track-done:** stop celebrating estimate accuracy where accuracy measures the estimator ([#99](https://github.com/nidelson/bmad-module-pulse/issues/99)) ([ce1d7bc](https://github.com/nidelson/bmad-module-pulse/commit/ce1d7bc09387098748d7cee37c866bed1d103c3f))

## [0.9.0](https://github.com/nidelson/bmad-module-pulse/compare/v0.8.7...v0.9.0) (2026-08-08)


### ⚠ BREAKING CHANGES

* **agent:** retire Levi, install Maxine as the Delivery Predictability Analyst ([#95](https://github.com/nidelson/bmad-module-pulse/issues/95))

### Features

* **agent:** retire Levi, install Maxine as the Delivery Predictability Analyst ([#95](https://github.com/nidelson/bmad-module-pulse/issues/95)) ([eda48b0](https://github.com/nidelson/bmad-module-pulse/commit/eda48b0b4c607822bfc7088957de614fb1309bb5))
* **bcp:** author the track-done to recalibrate sequence as one file ([#90](https://github.com/nidelson/bmad-module-pulse/issues/90)) ([1893c48](https://github.com/nidelson/bmad-module-pulse/commit/1893c483fbeb1f8fc2b284eb7d90593e099d5b53)), closes [#84](https://github.com/nidelson/bmad-module-pulse/issues/84)
* **bcp:** complete the port — baseline seeding and the orphaned coverage ([#92](https://github.com/nidelson/bmad-module-pulse/issues/92)) ([e88ebf5](https://github.com/nidelson/bmad-module-pulse/commit/e88ebf50d9c2ccee96d226c0dbea2955ffaf099d)), closes [#84](https://github.com/nidelson/bmad-module-pulse/issues/84)
* **bcp:** port the calibration cycle ([#89](https://github.com/nidelson/bmad-module-pulse/issues/89)) ([2cf2afa](https://github.com/nidelson/bmad-module-pulse/commit/2cf2afa710e28d924898198f18a637cd583057f7)), closes [#84](https://github.com/nidelson/bmad-module-pulse/issues/84)
* **bcp:** port the canonical ruler and lock it against silent drift ([#87](https://github.com/nidelson/bmad-module-pulse/issues/87)) ([1bc598d](https://github.com/nidelson/bmad-module-pulse/commit/1bc598d54b0db523755993013b6d7f97b0a547b8)), closes [#84](https://github.com/nidelson/bmad-module-pulse/issues/84)
* **bcp:** port the scoring engine and its 794 lines of tests ([#88](https://github.com/nidelson/bmad-module-pulse/issues/88)) ([d864913](https://github.com/nidelson/bmad-module-pulse/commit/d864913480fce1836be6cbd0166d07ad39170fe4)), closes [#84](https://github.com/nidelson/bmad-module-pulse/issues/84)
* **dashboard:** pick the leverage metric by estimation_method, not by field presence ([#94](https://github.com/nidelson/bmad-module-pulse/issues/94)) ([9b47867](https://github.com/nidelson/bmad-module-pulse/commit/9b4786706e11b7c62ee13c468c763dc2ab3bb730))


### Bug Fixes

* **bcp:** give the bcp_* settings a home that survives BCP's removal ([#91](https://github.com/nidelson/bmad-module-pulse/issues/91)) ([b26bbef](https://github.com/nidelson/bmad-module-pulse/commit/b26bbef1b6839fe5131cd0e554c1d4a171761a2e))
* **bcp:** restore the scoring trigger the port dropped ([#93](https://github.com/nidelson/bmad-module-pulse/issues/93)) ([13e47f8](https://github.com/nidelson/bmad-module-pulse/commit/13e47f8c66f4fdd6bae85da132ac39e16cc5a41f))
* **setup:** detect bmad-build and inject the hooks the user actually runs ([#85](https://github.com/nidelson/bmad-module-pulse/issues/85)) ([51b690b](https://github.com/nidelson/bmad-module-pulse/commit/51b690bc1d52b142f48c840e33f68624e9a797cc)), closes [#83](https://github.com/nidelson/bmad-module-pulse/issues/83)
* **tests:** scope the narrative guard to this checkout, and prove it reads something ([#98](https://github.com/nidelson/bmad-module-pulse/issues/98)) ([4095424](https://github.com/nidelson/bmad-module-pulse/commit/40954243f99578db087649a9f43f488e27792f22))


### Documentation

* **bcp:** tell the reader where scoring actually lives ([#96](https://github.com/nidelson/bmad-module-pulse/issues/96)) ([59c098e](https://github.com/nidelson/bmad-module-pulse/commit/59c098edaa729cb71f612a2bc5aad10a9ad6505b))

## [0.8.7](https://github.com/nidelson/bmad-module-pulse/compare/v0.8.6...v0.8.7) (2026-07-29)


### Bug Fixes

* **setup:** stop register-party-agent from flattening local edits on re-run ([#81](https://github.com/nidelson/bmad-module-pulse/issues/81)) ([8abe71f](https://github.com/nidelson/bmad-module-pulse/commit/8abe71fb9bb4508060b420788568cf8529372357))

## [0.8.6](https://github.com/nidelson/bmad-module-pulse/compare/v0.8.5...v0.8.6) (2026-07-25)


### Bug Fixes

* **dashboard,track-done:** divide h/BCP and the implied reference rate by the story's final BCP ([#79](https://github.com/nidelson/bmad-module-pulse/issues/79)) ([d2da6bf](https://github.com/nidelson/bmad-module-pulse/commit/d2da6bf35fc88b3685b923d732aa97d585692c3f))

## [0.8.5](https://github.com/nidelson/bmad-module-pulse/compare/v0.8.4...v0.8.5) (2026-07-18)


### Features

* **bmad-pulse-setup:** register Levi in the party-mode roster on install ([#77](https://github.com/nidelson/bmad-module-pulse/issues/77)) ([26db87e](https://github.com/nidelson/bmad-module-pulse/commit/26db87e508f353a62ad89d77d8735efa0478339e))


### Bug Fixes

* **bmad-pulse-setup:** run merge-config.py via uv run for PEP 723 tomlkit dep ([#76](https://github.com/nidelson/bmad-module-pulse/issues/76)) ([819ed54](https://github.com/nidelson/bmad-module-pulse/commit/819ed5424231b276bb954fc4548db5c72c5edf6b))

## [0.8.4](https://github.com/nidelson/bmad-module-pulse/compare/v0.8.3...v0.8.4) (2026-07-16)


### Features

* **config:** PULSE toml-first — resolve_config.py + fallback yaml ([#73](https://github.com/nidelson/bmad-module-pulse/issues/73)) ([#74](https://github.com/nidelson/bmad-module-pulse/issues/74)) ([af23b40](https://github.com/nidelson/bmad-module-pulse/commit/af23b40d5f076ff3e1b3fc6ad810b090a4ef26a5))

## [0.8.3](https://github.com/nidelson/bmad-module-pulse/compare/v0.8.2...v0.8.3) (2026-06-30)


### Features

* **dashboard:** trava conceitual — Alavancagem = vs REFERÊNCIA; novo header ([#71](https://github.com/nidelson/bmad-module-pulse/issues/71)) ([310c291](https://github.com/nidelson/bmad-module-pulse/commit/310c291478879877e6ea8499f49f349eb7016eb5))

## [0.8.2](https://github.com/nidelson/bmad-module-pulse/compare/v0.8.1...v0.8.2) (2026-06-28)


### Features

* **dashboard:** Previsibilidade como acurácia (100 − erro), não margem de erro crua ([#69](https://github.com/nidelson/bmad-module-pulse/issues/69)) ([3ebf0d3](https://github.com/nidelson/bmad-module-pulse/commit/3ebf0d32b9b1c6b2b447aa3c45f987112f0d755e))

## [0.8.1](https://github.com/nidelson/bmad-module-pulse/compare/v0.8.0...v0.8.1) (2026-06-28)


### Features

* **metrics:** alavancagem estável vs referência frozen + previsibilidade por story ([#67](https://github.com/nidelson/bmad-module-pulse/issues/67)) ([eb6c4d5](https://github.com/nidelson/bmad-module-pulse/commit/eb6c4d5fcb544acf745aad4f2c789628f47527b5)), closes [#65](https://github.com/nidelson/bmad-module-pulse/issues/65)

## [0.8.0](https://github.com/nidelson/bmad-module-pulse/compare/v0.7.1...v0.8.0) (2026-06-18)


### ⚠ BREAKING CHANGES

* **dashboard:** a seção do dashboard "🔮 Previsão de Capacidade" (extrapolação por leverage) foi substituída por "🔮 Previsão de Projeto" (BCP x h/BCP ± IC 90%). Quem parseava a seção antiga ou dependia da extrapolação por leverage deve migrar.

### Features

* **dashboard:** v0.8 previsibilidade para precificar (forecast BCP x h/BCP ± IC 90% + digest) ([#63](https://github.com/nidelson/bmad-module-pulse/issues/63)) ([0b9390f](https://github.com/nidelson/bmad-module-pulse/commit/0b9390ff708e2b4f79ea059b3c1432e2ea0da40a))

## [0.7.1](https://github.com/nidelson/bmad-module-pulse/compare/v0.7.0...v0.7.1) (2026-06-18)


### Features

* **dashboard:** saída do dashboard em PT-BR (jargão mantido) ([#61](https://github.com/nidelson/bmad-module-pulse/issues/61)) ([ea6ae3e](https://github.com/nidelson/bmad-module-pulse/commit/ea6ae3ecfdf76f8963dc26cec4fda548377431f9))

## [0.7.0](https://github.com/nidelson/bmad-module-pulse/compare/v0.6.0...v0.7.0) (2026-06-18)


### Features

* **track-start:** v0.7 a ação que importa (alerta de drift na estimativa + watch-list) ([#59](https://github.com/nidelson/bmad-module-pulse/issues/59)) ([eceb9d6](https://github.com/nidelson/bmad-module-pulse/commit/eceb9d6e99fe6fc3b181ab9ef0aeecfaca018333))

## [0.6.0](https://github.com/nidelson/bmad-module-pulse/compare/v0.5.0...v0.6.0) (2026-06-18)


### ⚠ BREAKING CHANGES

* **dashboard:** o General Statistics do dashboard foi reordenado (Predictability lidera, leverage vira contexto), colunas de leverage ganharam "(vs PLAN)" e a celebração do track-done passou a disparar por acurácia, não por magnitude de leverage. Parsers do dashboard e automações sobre "🔥 Exceptional" precisam atualizar.

### Features

* **dashboard:** v0.6 inverter o velocímetro (previsibilidade como métrica-herói, regime, celebração por acurácia) ([#57](https://github.com/nidelson/bmad-module-pulse/issues/57)) ([2d70eed](https://github.com/nidelson/bmad-module-pulse/commit/2d70eed0c20bc47c3cad52ee63b13db6120736e4))

## [0.5.0](https://github.com/nidelson/bmad-module-pulse/compare/v0.4.11...v0.5.0) (2026-06-18)


### ⚠ BREAKING CHANGES

* **dashboard:** a tabela BCP Productivity do dashboard ganhou colunas Segment e n e a célula h/BCP agora carrega faixa [low-high]. Ferramentas que parseiam o markdown do dashboard precisam atualizar. O dashboard legível e todas as seções sem BCP ficam inalterados.

### Features

* **dashboard:** v0.5 engine de medição honesto (média geométrica, segmentação, faixa de confiança, anti-Goodhart) ([#56](https://github.com/nidelson/bmad-module-pulse/issues/56)) ([b5ea720](https://github.com/nidelson/bmad-module-pulse/commit/b5ea720a4e116a8de516792093212cc1aa2c2e7c))


### Documentation

* **readme:** reposicionar em torno de previsibilidade + tornar PT-BR primário ([#54](https://github.com/nidelson/bmad-module-pulse/issues/54)) ([8169ca4](https://github.com/nidelson/bmad-module-pulse/commit/8169ca42516aaeb7e6461b6faa658dce9d5ed1ef))

## [0.4.11](https://github.com/nidelson/bmad-module-pulse/compare/v0.4.10...v0.4.11) (2026-05-31)


### Features

* **pulse:** opt-in auto-dashboard via on_complete (pulse_auto_dashboard) ([#52](https://github.com/nidelson/bmad-module-pulse/issues/52)) ([6b93259](https://github.com/nidelson/bmad-module-pulse/commit/6b93259a323b17331c31eaff6192b574595fa85b))

## [0.4.10](https://github.com/nidelson/bmad-module-pulse/compare/v0.4.9...v0.4.10) (2026-05-22)


### Bug Fixes

* **setup:** make track-start auto-trigger an executed activation step ([#48](https://github.com/nidelson/bmad-module-pulse/issues/48)) ([440aa0a](https://github.com/nidelson/bmad-module-pulse/commit/440aa0a08d020e769d666fc173bf19f60d68e244)), closes [#47](https://github.com/nidelson/bmad-module-pulse/issues/47)

## [0.4.9](https://github.com/nidelson/bmad-module-pulse/compare/v0.4.8...v0.4.9) (2026-05-20)


### Bug Fixes

* **setup:** align module-help.csv header with BMAD canonical schema ([#45](https://github.com/nidelson/bmad-module-pulse/issues/45)) ([ac42b65](https://github.com/nidelson/bmad-module-pulse/commit/ac42b6579f6b6663187301785ee9c6326e764740)), closes [#42](https://github.com/nidelson/bmad-module-pulse/issues/42)

## [0.4.8](https://github.com/nidelson/bmad-module-pulse/compare/v0.4.7...v0.4.8) (2026-05-19)


### Features

* add bmad-pulse-track-backfill for retroactive HI/HF recording ([#43](https://github.com/nidelson/bmad-module-pulse/issues/43)) ([064816d](https://github.com/nidelson/bmad-module-pulse/commit/064816d332bf8a3837bb97f26acbdd25ec51c4c8)), closes [#41](https://github.com/nidelson/bmad-module-pulse/issues/41)

## [0.4.7](https://github.com/nidelson/bmad-module-pulse/compare/v0.4.6...v0.4.7) (2026-05-17)


### Features

* add pulse_estimation_method=bcp for Business Complexity Points integration ([#39](https://github.com/nidelson/bmad-module-pulse/issues/39)) ([c5dfe39](https://github.com/nidelson/bmad-module-pulse/commit/c5dfe3987ff1c100bc6708b97c86493f736198ac))

## [0.4.6](https://github.com/nidelson/bmad-module-pulse/compare/v0.4.5...v0.4.6) (2026-05-17)


### Bug Fixes

* **setup:** idempotent skill reconcile to self-heal updates over existing installs ([#37](https://github.com/nidelson/bmad-module-pulse/issues/37)) ([907c03f](https://github.com/nidelson/bmad-module-pulse/commit/907c03f40ea6f687c7dc76999df7515bb062d573))

## [0.4.5](https://github.com/nidelson/bmad-module-pulse/compare/v0.4.4...v0.4.5) (2026-05-12)


### Features

* BMAD v6.6.0 conformance (Levi consolidation + customize.toml parity + module.yaml at root) ([#34](https://github.com/nidelson/bmad-module-pulse/issues/34)) ([6419e61](https://github.com/nidelson/bmad-module-pulse/commit/6419e611c865f45959cd3480cf42b55bf5024eb4))

## [0.4.4](https://github.com/nidelson/bmad-module-pulse/compare/v0.4.3...v0.4.4) (2026-05-06)


### Features

* **track-done:** structured halts with approval_wait subtraction ([#28](https://github.com/nidelson/bmad-module-pulse/issues/28)) ([ea237bd](https://github.com/nidelson/bmad-module-pulse/commit/ea237bda7b36cd30ba2a2b473e00f3928a06e566)), closes [#18](https://github.com/nidelson/bmad-module-pulse/issues/18)

## [0.4.3](https://github.com/nidelson/bmad-module-pulse/compare/v0.4.2...v0.4.3) (2026-05-03)


### Continuous Integration

* **release-please:** allow PAT for triggering downstream workflows ([#26](https://github.com/nidelson/bmad-module-pulse/issues/26)) ([4c7ea56](https://github.com/nidelson/bmad-module-pulse/commit/4c7ea562601e36fd18ffca95c2d503e132dd443e))

## [0.4.2](https://github.com/nidelson/bmad-module-pulse/compare/v0.4.1...v0.4.2) (2026-05-01)


### Documentation

* **readme:** clarify v1.0 roadmap as a pitch to BMAD core ([#22](https://github.com/nidelson/bmad-module-pulse/issues/22)) ([b576b58](https://github.com/nidelson/bmad-module-pulse/commit/b576b5824ae7de624ec3c8b0c85f69ca91a9cf8d))
* **readme:** replace static image with inline dashboard snippet + examples folder ([85389e7](https://github.com/nidelson/bmad-module-pulse/commit/85389e739153ce3b9867c9755734319beeb742d5))


### Miscellaneous

* add CONTRIBUTING.md and SECURITY.md (community standards) ([#24](https://github.com/nidelson/bmad-module-pulse/issues/24)) ([aabba1a](https://github.com/nidelson/bmad-module-pulse/commit/aabba1abf3ca5b539d71235b4ff750668c1558ec))
* add Contributor Covenant 2.1 Code of Conduct ([#23](https://github.com/nidelson/bmad-module-pulse/issues/23)) ([31678cf](https://github.com/nidelson/bmad-module-pulse/commit/31678cfd84d1598bb37558296b0fffcfd4220aec))
* add GitHub issue and pull request templates ([#25](https://github.com/nidelson/bmad-module-pulse/issues/25)) ([03a4f53](https://github.com/nidelson/bmad-module-pulse/commit/03a4f53ebc7aec7c8d05a3abb020ca26f736e9e2))

## [0.4.1](https://github.com/nidelson/bmad-module-pulse/compare/v0.4.0...v0.4.1) (2026-04-30)


### Bug Fixes

* **pulse-setup:** drop redundant {project-root} prefix from path result templates ([#16](https://github.com/nidelson/bmad-module-pulse/issues/16)) ([b9ddbca](https://github.com/nidelson/bmad-module-pulse/commit/b9ddbcae75322ec4315542b26bc68ad56eaf2799)), closes [#15](https://github.com/nidelson/bmad-module-pulse/issues/15)

## [0.4.0](https://github.com/nidelson/bmad-module-pulse/compare/v0.3.2...v0.4.0) (2026-04-27)


### ⚠ BREAKING CHANGES

* drops BMAD <6.4.0 support; auto-tracking now via _bmad/custom/*.toml.
* skill folders and slash commands renamed pulse-* → bmad-pulse-*.

### Features

* migrate to BMAD 6.4.0 customize.toml and rename skills to bmad-pulse-* ([#12](https://github.com/nidelson/bmad-module-pulse/issues/12)) ([fcd8ba0](https://github.com/nidelson/bmad-module-pulse/commit/fcd8ba0e76e6dc766a3c160d7cd5928f1e541a38))

## [0.3.2](https://github.com/nidelson/bmad-module-pulse/compare/v0.3.1...v0.3.2) (2026-04-16)


### Bug Fixes

* **ci:** configure release-please jsonpath for marketplace.json and module.yaml ([3fc83a5](https://github.com/nidelson/bmad-module-pulse/commit/3fc83a5483cb70bfd3a60398fe8ba2abd3ce2020))

## [0.3.1](https://github.com/nidelson/bmad-module-pulse/compare/v0.3.0...v0.3.1) (2026-04-16)


### Bug Fixes

* **ci:** bump patch for fix commits in pre-major releases ([#9](https://github.com/nidelson/bmad-module-pulse/issues/9)) ([959de34](https://github.com/nidelson/bmad-module-pulse/commit/959de3465da6b3acab697d3ee6642cfb70d9f3ce))
* **pulse-setup:** detect workflow format and inject XML or Markdown ([a36e514](https://github.com/nidelson/bmad-module-pulse/commit/a36e514dae472e3aba7c40e2d5a195042662e34f))

## [0.3.0](https://github.com/nidelson/bmad-module-pulse/compare/v0.2.0...v0.3.0) (2026-04-12)


### Features

* **agent:** auto-register Levi via bmad-skill-manifest ([fa68967](https://github.com/nidelson/bmad-module-pulse/commit/fa68967f1b2b83bb714f29d7a5ffb5a51ccefcd5))
* **agent:** register Levi via bmad-skill-manifest.yaml for auto-discovery ([ae2fbfd](https://github.com/nidelson/bmad-module-pulse/commit/ae2fbfd2e69b3ecda36e72c43615a21fbcb8c8f4))
* PULSE module v0.1.0 — initial release ([af57dd1](https://github.com/nidelson/bmad-module-pulse/commit/af57dd1198997a3f2212d57d4799bf5470c588f4))
* PULSE module v1.0.0 — AI Leverage metrics for BMAD ([59e27a0](https://github.com/nidelson/bmad-module-pulse/commit/59e27a06a4384348bf12201f743f5b5f9115e492))
* **setup:** add auto-integration with bmad-dev-story for transparent tracking ([b389a8b](https://github.com/nidelson/bmad-module-pulse/commit/b389a8b572ae2ae543925741a4ddc2150f6b1c57))


### Bug Fixes

* **ci:** release-please configuration for v0.1.0 ([c685f79](https://github.com/nidelson/bmad-module-pulse/commit/c685f79d19e4e06742b622925c1f8e6005ace5e2))
* **ci:** set release-please manifest to 0.0.0 for correct initial release ([9a3a08b](https://github.com/nidelson/bmad-module-pulse/commit/9a3a08bbadb17291a8519f99fba4480a92c912f6))
* **ci:** set target-branch to main for release-please ([c6fe5ba](https://github.com/nidelson/bmad-module-pulse/commit/c6fe5ba61a3cf2c85ccd208dba471dd7aea2f974))
* **setup:** register Levi in agent-manifest.csv for Party Mode ([7ed422c](https://github.com/nidelson/bmad-module-pulse/commit/7ed422cee78018c6f97262f7563e8dd58b68b941))
* **skills:** align SKILL.md name with directory for 2 skills ([6148438](https://github.com/nidelson/bmad-module-pulse/commit/6148438cc1faa01f472cd1b051e61bc70abe84b5))
* **skills:** align SKILL.md name with directory for pulse-dashboard and pulse-track-start ([6f6cf9b](https://github.com/nidelson/bmad-module-pulse/commit/6f6cf9b4be2dee4682372ac48a6b23cd32e35e20))


### Continuous Integration

* add release-please for automated changelog and releases ([70bad80](https://github.com/nidelson/bmad-module-pulse/commit/70bad800614839b5275cc312a5afc8f977419190))


### Miscellaneous

* add GitHub Sponsors funding configuration ([98ec673](https://github.com/nidelson/bmad-module-pulse/commit/98ec673f8c17b61bf3df2c556929a678a7a2a0eb))
* **main:** release 0.1.0 ([6c2f1b6](https://github.com/nidelson/bmad-module-pulse/commit/6c2f1b63775fcc5e5ff2e67f6fe843fee3eb41b3))
* **main:** release 0.2.0 ([37b77f5](https://github.com/nidelson/bmad-module-pulse/commit/37b77f57b825f5e2a0757b2fd05c4838e61315ac))
* **main:** release 0.2.0 ([585ab32](https://github.com/nidelson/bmad-module-pulse/commit/585ab32db435c715e59dde49c54cd617de977200))
* **main:** release 1.0.0 ([69028f5](https://github.com/nidelson/bmad-module-pulse/commit/69028f557a229ff519d2aa5a0b02588bafb26d5c))
* remove internal implementation plan from repo ([dc8eb2d](https://github.com/nidelson/bmad-module-pulse/commit/dc8eb2d5bf0e76bec8e8a7266e366b6c5e4b0e9a))
* set initial version to 0.1.0 ([cfa6d78](https://github.com/nidelson/bmad-module-pulse/commit/cfa6d7838de20bb2431a7e279c41f3b64dc57593))

## [0.2.0](https://github.com/nidelson/bmad-module-pulse/compare/v0.1.0...v0.2.0) (2026-04-11)


### Features

* **agent:** register Levi via bmad-skill-manifest.yaml for auto-discovery ([ae2fbfd](https://github.com/nidelson/bmad-module-pulse/commit/ae2fbfd2e69b3ecda36e72c43615a21fbcb8c8f4))


### Bug Fixes

* **setup:** register Levi in agent-manifest.csv for Party Mode ([7ed422c](https://github.com/nidelson/bmad-module-pulse/commit/7ed422cee78018c6f97262f7563e8dd58b68b941))

## 0.1.0 (2026-04-11)


### Features

* PULSE module v0.1.0 — initial release ([af57dd1](https://github.com/nidelson/bmad-module-pulse/commit/af57dd1198997a3f2212d57d4799bf5470c588f4))
* PULSE module v1.0.0 — AI Leverage metrics for BMAD ([59e27a0](https://github.com/nidelson/bmad-module-pulse/commit/59e27a06a4384348bf12201f743f5b5f9115e492))
* **setup:** add auto-integration with bmad-dev-story for transparent tracking ([b389a8b](https://github.com/nidelson/bmad-module-pulse/commit/b389a8b572ae2ae543925741a4ddc2150f6b1c57))


### Bug Fixes

* **ci:** release-please configuration for v0.1.0 ([c685f79](https://github.com/nidelson/bmad-module-pulse/commit/c685f79d19e4e06742b622925c1f8e6005ace5e2))
* **ci:** set release-please manifest to 0.0.0 for correct initial release ([9a3a08b](https://github.com/nidelson/bmad-module-pulse/commit/9a3a08bbadb17291a8519f99fba4480a92c912f6))
* **ci:** set target-branch to main for release-please ([c6fe5ba](https://github.com/nidelson/bmad-module-pulse/commit/c6fe5ba61a3cf2c85ccd208dba471dd7aea2f974))
* **setup:** register Levi in agent-manifest.csv for Party Mode ([7ed422c](https://github.com/nidelson/bmad-module-pulse/commit/7ed422cee78018c6f97262f7563e8dd58b68b941))


### Continuous Integration

* add release-please for automated changelog and releases ([70bad80](https://github.com/nidelson/bmad-module-pulse/commit/70bad800614839b5275cc312a5afc8f977419190))


### Miscellaneous

* add GitHub Sponsors funding configuration ([98ec673](https://github.com/nidelson/bmad-module-pulse/commit/98ec673f8c17b61bf3df2c556929a678a7a2a0eb))
* remove internal implementation plan from repo ([dc8eb2d](https://github.com/nidelson/bmad-module-pulse/commit/dc8eb2d5bf0e76bec8e8a7266e366b6c5e4b0e9a))
* set initial version to 0.1.0 ([cfa6d78](https://github.com/nidelson/bmad-module-pulse/commit/cfa6d7838de20bb2431a7e279c41f3b64dc57593))
