# 0004: Windows har ingen filrettigheder (file modes)

`load_login` afviser en login-fil, som gruppe eller andre kan læse (`chmod 600`). På Windows springes det tjek over. `config_set` beder også om rettigheden `0o700` på mappen og `0o600` på filen; Windows ignorerer begge dele.

## Hvorfor

Windows har ingen POSIX-rettighedsbits. Python rapporterer alle filer som `0o666`, så tjekket afviste enhver login-fil, og `shopping-mcp login <store> --from-env` kunne aldrig virke på Windows (fundet ved den første Windows CI-kørsel, #91). At tjekke den rigtige Windows ACL kræver en ny afhængighed (`pywin32`) til en fallback, som få bruger.

## Konsekvenser

- På Windows er filen kun lige så privat som sin mappe. Standardmappen `~/.config/shopping-mcp` ligger i brugerprofilen, som kun den bruger (og administratorer) kan læse. En `SHOPPING_CONFIG_DIR` i en delt mappe giver ingen advarsel.
- Nøgleringen (Windows Credential Locker) er fortsat den anbefalede måde at logge ind på i Windows. Filen er en fallback, ligesom på alle andre styresystemer.
- macOS og Linux beholder tjekket.
