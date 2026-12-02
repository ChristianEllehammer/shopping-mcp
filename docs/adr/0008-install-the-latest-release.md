# 0008: Installér den seneste udgivelse

Installationskommandoerne i README og dokumentationen bruger `uvx shopping-mcp@latest`, ikke en fastlåst version.

## Hvorfor

- Med en fastlåst version bliver hver bruger hængende på den version, de installerede. Rettelser til butikkerne (et ændret API, en ny køside) når dem aldrig, medmindre de selv redigerer deres konfiguration.
- Med `@latest` tjekker uvx PyPI ved hver opstart og kører den nyeste udgivelse.
- Et push til `main` rammer stadig ingen. Kun et tag på `main` laver en udgivelse, og `pypi`-miljøet kræver vedligeholderens godkendelse, før PyPI får den (Trusted Publishing, ingen upload-token).

## Omkostning

- En fejlbehæftet udgivelse rammer alle ved deres næste opstart. Løsningen er en ny patch-udgivelse, som når dem på samme måde.
- En stjålet GitHub-konto hos en vedligeholder kunne pushe et tag og godkende udrulningen. En fastlåst version ville ikke redde brugere, der alligevel opdaterer; 2FA på GitHub og PyPI er værnet. Der findes ingen PyPI upload-token at stjæle.
- Brugere, der selv vil vælge, hvornår de opdaterer, låser selv en version fast, fx `shopping-mcp@1.5.2`. `docs/security.md` beskriver hvordan.

`tests/test_registry.py` fejler, hvis en installationskommando i README eller `docs/` bruger andet end `@latest`.
