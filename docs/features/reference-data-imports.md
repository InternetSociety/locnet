# Reference data imports

LocNet takes the default values of a country from reference tables. The data in these tables comes from publishers such as the World Bank and the United Nations. A reference data import brings a release of a publisher into LocNet. An administrator does the import in a browser. A public page shows the release that each table holds.

## The datasets

A dataset is one publisher file, together with the table or tables that the file fills.

| Dataset | Table | Publisher file | Default value that the table supplies |
| --- | --- | --- | --- |
| GDP per capita | `wb_gdp_cap` | World Bank indicator `NY.GDP.PCAP.CD` | GDP per capita |
| Population growth | `wb_pop_growth` | World Bank indicator `SP.POP.GROW` | Population growth rate |
| Inflation | `imf_inf` | World Bank indicator `FP.CPI.TOTL.ZG` | Inflation |
| Doing Business | `wb_power_price` and `wb_power_install` | World Bank Doing Business historical data workbook | Price of mains power, and cost to install mains power |
| Population by age | `unpop` | United Nations World Population Prospects, population by five-year age group | Share of the population that does not use the network |
| Household size | `un_hh_size` | United Nations household size and composition workbook | Household size |
| Labour share | `ilo_labour_share` | ILOSTAT indicator `LAP_2GDP_NOC_RT` | Labour share of GDP |
| Corporate tax | `damodaran_corp_tax` | Damodaran country risk premium workbook | Corporate tax rate |

- No table name holds a year.
- The `countries` table is not a dataset. It has no import. Every import identifies countries with it.
- In this definition, a country is an entry of the `countries` table. The table holds countries and territories, for example Niue, Tokelau, and Hong Kong.

## What the tables hold

Each table identifies a country by the three-letter code of the country in the `countries` table.

- `wb_gdp_cap`, `wb_pop_growth`, `imf_inf`, `wb_power_price`, `wb_power_install`, and `ilo_labour_share` hold one row for each country and year: the country, the year, and the value. A row exists only when the publisher has a value.
- `unpop` holds one row for each country and age group: the country, the first and last age of the group, and the number of people. The last group, 100 years and older, has no last age. All rows are for one year.
- `un_hh_size` holds one row for each household survey: the country, the category of the data source, the reference date, and the average household size. The rows keep the order of the workbook.
- `damodaran_corp_tax` holds one row for each country: the country and the corporate tax rate.

A table holds a row only for an entry of the `countries` table. It holds no row for a region, an income group, or a place that the `countries` table lacks.

## How the application takes a default value

- For a table with one row for each country and year, the default value of a country is the value of the newest year that has a row for that country.
- The default household size of a country is the average household size of the survey with the latest reference date. When several surveys have that date, the default comes from the one that is first in the workbook.
- The share of the population that does not use the network is the number of people younger than 10 years or 80 years and older, as a percentage of all people of the country.
- The default corporate tax rate is the rate of the table as a percentage, with two decimal places. A rate of 0.2614 gives 26.14. The corporate tax field of the form has a step of 0.01.
- When a table has no value for a country, the application uses its fixed fallback value and shows the field in red.

## Years that an import keeps

An import of a table with one row for each country and year keeps only the newest years of the file. The newest year is the newest year for which the file has a value for at least one country.

| Table | Years kept |
| --- | --- |
| `wb_gdp_cap` | 4 |
| `wb_pop_growth` | 4 |
| `imf_inf` | 6 |
| `wb_power_price` | 6 |
| `wb_power_install` | 11 |
| `ilo_labour_share` | 1 |

A country whose newest value is older than the years kept has no row, and gets the fallback value.

## Who can import

- The reference data page is at `/admin/reference-data`.
- A signed-in administrator sees a "Reference Data" button beside the "Admin Panel" button.
- Only a signed-in administrator can use the page and the addresses below it.
- A visitor who is not signed in is redirected to `/login` with HTTP 303.
- A disabled account is treated as not signed in.
- A signed-in user who is not an administrator receives HTTP 403.
- Every request that changes data uses `POST` and has the CSRF protection of the application.

## The reference data page

The page lists each dataset. For each dataset it shows:

- The name of the dataset, its table or tables, and the publisher file that the import expects.
- The release in use:
  - The release label.
  - The first and the last year of the data in each table. For `unpop`, the year of the data. For `un_hh_size`, the years of the first and the last reference date. `damodaran_corp_tax` has no years.
  - The time of the import and the email address of the administrator who did it.
  - The name of the uploaded file, its SHA-256 checksum, and the number of rows in each table.
- The earlier imports of the dataset, newest first, with the same facts.
- A form to upload a file.

The page also lists the `countries` table, as a table without an import.

The page does not show whether a table was changed in the database editor after its import.

## The steps of an import

### 1. Upload

- The administrator selects the publisher file, as the publisher supplies it.
- The administrator types a release label. The label is the name that the publisher gives the release, for example "World Population Prospects 2024". The application removes the spaces at both ends. The label must then have from 1 through 100 characters.
- For the population by age dataset, the administrator also enters the year of the data to take from the file. The page proposes the current calendar year.

### 2. Check

The application reads the file with the parser of the dataset. Each file format of a publisher has its own parser. The import stops with an error message, and changes nothing, when:

- The file is not in the format that the parser expects.
- The file unpacks to more than 300 MB.
- A sheet or a column that the parser needs is absent.
- The file is for a different indicator.
- A value that must be a number is not a number. A marker that the publisher uses for "no value" is not an error.
- The year that the administrator entered is not in the file.
- No country has a value.

### 3. Country mapping

Each parser reads one identifier for the place of each row: a code or a name.

- The application looks for the identifier in the alias entries of the dataset. An alias entry gives the country of the identifier, or states that the identifier is not a country or territory of the `countries` table.
- When the dataset has no alias entry for the identifier, the application looks for it in the `countries` table. A three-letter code must equal the three-letter code of a country. A numeric code must equal the numeric code of a country, compared as a number. A country that has no numeric code matches no numeric code. A name must equal the name of a country.
- When the application finds neither, the identifier is unmatched.

When the file has unmatched identifiers, the application shows them before the report. For each one the administrator selects an entry of the `countries` table, or selects "Not a country or territory". The import continues only when every unmatched identifier has a selection. The application keeps the selections with the upload. It saves them as alias entries of the dataset only when the administrator confirms the import. The next import of the dataset then does not ask again. When the import is cancelled or discarded, the selections go with it, and the next upload asks again.

When the file has no unmatched identifier, this step does not appear.

The import skips each row whose identifier is not a country or territory of the `countries` table.

### 4. Report

The application shows what the import does, before it changes a table:

- The number of rows that the parser read.
- The years of the data that the import keeps.
- The number of identifiers that match an entry of the `countries` table, and the number that are not a country or territory.
- The number of countries in the `countries` table that get a value, and the number that get none.
- The number of countries whose default value differs from the default value that the table gives at that time. This includes a country that gains a value or loses its value.

When a dataset has more than one table, the report shows the number of rows read and the numbers of identifiers once, for the file. It shows the years kept, the numbers of countries with and without a value, and the number of countries whose default value differs once for each table, below the name of the table.

The report has a control to confirm the import and a control to cancel it. The control to confirm names the tables that it replaces.

### 5. Confirm

- When the administrator confirms, the application replaces all rows of each table of the dataset with the rows from the file, saves the selections of the country mapping as alias entries, and adds the import to the import log. This is one transaction. When it fails, no table changes.
- When the administrator cancels, the application discards the upload.
- The application discards an upload that is not confirmed after 24 hours.
- A dataset has one upload in progress at most. A second upload for the dataset discards the first.

## The parsers

### World Bank indicator file

The GDP per capita, population growth, and inflation datasets use this parser.

- The file is the zip archive that the World Bank supplies for one indicator.
- The archive holds one data file. Its name starts with `API_` and the indicator code. The archive also holds two metadata files, which the parser does not read.
- The data file is a CSV file. Four lines come before the header line.
- The header line holds `Country Name`, `Country Code`, `Indicator Name`, `Indicator Code`, and then one column for each year.
- The parser checks that `Indicator Code` in every row is the indicator of the dataset.
- The identifier of a row is `Country Code`.
- An empty cell means no value.

### Doing Business workbook

- The file is the Excel workbook with the historical data of the Doing Business reports.
- The parser reads the sheet `All Data`. Row 3 holds the topic of each group of columns. Row 4 holds the name of each column.
- The identifier of a row is `Country code`.
- The year of a row is `DB Year` minus one. The report of a year holds the data of the year before.
- `wb_power_install` takes the column `Cost (% of income per capita)` of the topic `Getting electricity`.
- `wb_power_price` takes the column of the topic `Getting electricity` whose name starts with `Price of electricity (US cents per kWh)`.
- The workbook stores its numbers as text. A cell holds a value when its content is a number, stored as text or as a number. An empty cell, or a cell with any other text, means no value. `No Practice` is such a text.
- For an economy that the reports measure in two cities, the workbook holds a row for each city and a row for the whole economy. The alias entries of the dataset make the import take the row for the whole economy.

One import replaces both tables.

### World Population Prospects file

- The file is the compressed CSV file `PopulationByAge5GroupSex` of the medium variant.
- The parser reads the rows whose `Variant` is `Medium`, whose `LocTypeName` is `Country/Area`, and whose `Time` is the year that the administrator entered.
- The identifier of a row is `ISO3_code`.
- The first age of a group is `AgeGrpStart`. The last age is the first age plus `AgeGrpSpan` minus one. A span of -1 means that the group has no last age.
- `PopTotal` holds thousands of people. The table holds people.

### Household size workbook

- The file is the Excel workbook of the United Nations database on household size and composition.
- The parser finds the data sheet by its header row. The header row starts with `Country or area`, `ISO Code`, `Data source category`, `Reference date (dd/mm/yyyy)`, and `Average household size (number of members)`.
- The identifier of a row is `ISO Code`, the numeric code of the country.
- The reference date is an Excel date, or text in the form day/month/year.
- A row whose average household size is `..` has no value. The import skips it.

### ILOSTAT labour share file

- The file is the CSV file that ILOSTAT supplies for the indicator `LAP_2GDP_NOC_RT`, labour income share as a percentage of GDP.
- The columns are `ref_area`, `source`, `indicator`, `time`, `obs_value`, and `obs_status`.
- The parser checks that `indicator` in every row is `LAP_2GDP_NOC_RT`.
- The identifier of a row is `ref_area`.
- An `obs_status` of `I` marks a value that the ILO imputed for a country without data. The import skips these rows.
- The file can hold years in the future, as projections. The newest year can be such a year.

### Damodaran workbook

- The file is the Excel workbook of country risk premiums that Aswath Damodaran publishes.
- The parser reads the sheet `PRS Worksheet`. Its first row holds the column names. The parser takes the columns `Country` and `Tax Rate`.
- The identifier of a row is `Country`, the name of the country in words.
- A `Tax Rate` cell holds a value when its content is a number, stored as a number or as text. An empty cell, or a cell with any other text, means no value. The import skips the row.

## The alias table

The `country_alias` table holds the alias entries. An entry has a dataset, an identifier, and either a country or the statement that the identifier is not a country or territory of the `countries` table.

- An identifier can have a different entry in each dataset.
- The table starts with an entry for each identifier in the publisher files of December 2026 that is not a code or a name in the `countries` table. With these entries, an import of those files has no unmatched identifier.
- An administrator can view and change the table in the database editor. When a place is added to the `countries` table, an administrator changes the alias entries of that place there. The next import of each dataset then brings its data.

## The import log

The `reference_data_import` table holds one entry for each import, and one entry for the data of each dataset that comes with LocNet.

- An entry holds the facts that the reference data page shows.
- An entry for data that comes with LocNet has a release label and the years of the data. It has no import time, no administrator, no file name, and no checksum.
- The database editor does not show the table.

The data that comes with LocNet has these release labels:

| Dataset | Release label |
| --- | --- |
| GDP per capita | World Bank, data to 2023 |
| Population growth | World Bank, data to 2023 |
| Inflation | World Bank, data to 2024 |
| Doing Business | Doing Business 2020 |
| Population by age | World Population Prospects 2024, year 2025 |
| Household size | Household Size and Composition 2022 |
| Labour share | UN SDG database, data to 2024 |
| Corporate tax | Damodaran, data to 31 December 2025 |

## The data sources page

- The data sources page is at `/data-sources`. Every visitor can see it.
- For each dataset, the page shows the default value or values that the dataset supplies, the publisher, the release label in use, and the years of the data.
- The page takes the release label and the years from the import log. It shows the release that the server uses at that time.
- The documentation has a link to the page. The documentation holds no list of the sources of these datasets.
- A tooltip in the application that names the source of a default value names the publisher only. It names no year.

## Language

- The reference data page, the steps of an import, and the data sources page are in the language of the application.
- A `lang` parameter in the address selects the language, as it does for the documentation page. The languages are English (`en`) and Spanish (`es`). Any other value gives English.
- Each link and each form of these pages keeps the selected language.
- The `text` reference table holds the text of these pages.
- A release label is shown as the administrator typed it. The name of a publisher, the name of a publisher file, and the name of a table are not translated.

## Text

The `text` reference table holds these elements.

### Reference data page and import steps

| Element | English | Spanish |
| --- | --- | --- |
| `refdata_title` | Reference Data | Datos de referencia |
| `refdata_dataset` | Dataset | Conjunto de datos |
| `refdata_tables` | Tables | Tablas |
| `refdata_publisher_file` | Publisher file | Archivo de la fuente |
| `refdata_release_in_use` | Release in use | Versión en uso |
| `refdata_release_label` | Release label | Etiqueta de la versión |
| `refdata_data_years` | Years of the data | Años de los datos |
| `refdata_data_year` | Year of the data | Año de los datos |
| `refdata_imported_at` | Imported | Importado |
| `refdata_imported_by` | Imported by | Importado por |
| `refdata_file_name` | File name | Nombre del archivo |
| `refdata_checksum` | SHA-256 checksum | Suma de comprobación SHA-256 |
| `refdata_rows` | Rows | Filas |
| `refdata_earlier_imports` | Earlier imports | Importaciones anteriores |
| `refdata_included` | Included with LocNet | Incluido con LocNet |
| `refdata_no_import` | This table has no import. | Esta tabla no tiene importación. |
| `refdata_file` | File | Archivo |
| `refdata_upload` | Upload | Subir |
| `refdata_mapping_title` | Match places to countries | Asignar lugares a países |
| `refdata_mapping_intro` | The file names these places. Select a country or territory for each one, or select "Not a country or territory". | El archivo nombra estos lugares. Seleccione un país o territorio para cada uno, o seleccione «No es un país ni un territorio». |
| `refdata_not_listed` | Not a country or territory | No es un país ni un territorio |
| `refdata_continue` | Continue | Continuar |
| `refdata_report_title` | Import report | Informe de importación |
| `refdata_report_rows_read` | Rows read | Filas leídas |
| `refdata_report_years` | Years kept | Años conservados |
| `refdata_report_countries` | Identifiers that are a country or territory | Identificadores que son un país o territorio |
| `refdata_report_not_countries` | Identifiers that are not a country or territory | Identificadores que no son un país ni un territorio |
| `refdata_report_with_value` | Countries with a value | Países con valor |
| `refdata_report_without_value` | Countries without a value | Países sin valor |
| `refdata_report_changed` | Countries whose default value changes | Países cuyo valor predeterminado cambia |
| `refdata_confirm` | Replace | Reemplazar |
| `refdata_cancel` | Cancel | Cancelar |
| `refdata_done` | The import is complete. | La importación está completa. |
| `refdata_error_format` | The file is not in the expected format. | El archivo no tiene el formato esperado. |
| `refdata_error_unpacked_size` | The file unpacks to more than 300 MB. | El archivo descomprimido supera los 300 MB. |
| `refdata_error_missing` | The file lacks a sheet or a column that the import needs. | Al archivo le falta una hoja o una columna que la importación necesita. |
| `refdata_error_indicator` | The file is for a different indicator. | El archivo corresponde a otro indicador. |
| `refdata_error_number` | The file holds a value that is not a number. | El archivo contiene un valor que no es un número. |
| `refdata_error_year` | The file does not hold the year that you entered. | El archivo no contiene el año que usted indicó. |
| `refdata_error_no_values` | The file holds no value for any country. | El archivo no contiene ningún valor para ningún país. |
| `refdata_error_label` | Enter a release label of 1 to 100 characters. | Escriba una etiqueta de versión de 1 a 100 caracteres. |
| `refdata_error_expired` | The upload is no longer available. Upload the file again. | La carga ya no está disponible. Suba el archivo de nuevo. |

- The "Reference Data" button uses `refdata_title`.
- The control that confirms an import shows `refdata_confirm`, followed by the names of the tables that it replaces.

### Names of the datasets

| Element | English | Spanish |
| --- | --- | --- |
| `refdata_ds_gdp` | GDP per capita | PIB per cápita |
| `refdata_ds_pop_growth` | Population growth | Crecimiento de la población |
| `refdata_ds_inflation` | Inflation | Inflación |
| `refdata_ds_doing_business` | Doing Business | Doing Business |
| `refdata_ds_population` | Population by age | Población por edad |
| `refdata_ds_household` | Household size | Tamaño del hogar |
| `refdata_ds_labour` | Labour share | Participación del trabajo |
| `refdata_ds_corp_tax` | Corporate tax | Impuesto corporativo |

### Data sources page

| Element | English | Spanish |
| --- | --- | --- |
| `sources_title` | Data sources | Fuentes de datos |
| `sources_intro` | LocNet takes the default values of a country from these sources. | LocNet toma los valores predeterminados de un país de estas fuentes. |
| `sources_default` | Default value | Valor predeterminado |
| `sources_publisher` | Publisher | Fuente |
| `sources_release` | Release | Versión |
| `sources_years` | Years of the data | Años de los datos |
| `sources_def_gdp` | GDP per capita | PIB per cápita |
| `sources_def_labour` | Labour share of GDP | Participación del trabajo en el PIB |

The data sources page names the other default values with the labels that the application has for their fields:

| Default value | Element |
| --- | --- |
| Population growth rate | `pop_growth_rate` |
| Inflation | `inflation` |
| Price of mains power | `mains_power_cost_kwh` |
| Cost to install mains power | `mains_power_installation_cost` |
| Share of the population that does not use the network | `non_users_pct` |
| Household size | `hh_size` |
| Corporate tax rate | `corp_tax` |

The link to the data sources page in the documentation uses `sources_title`.

### Tooltip of the household size

| Element | English | Spanish |
| --- | --- | --- |
| `hh_size_desc` | Default value sourced from the United Nations Department of Economic and Social Affairs | Valor predeterminado obtenido del Departamento de Asuntos Económicos y Sociales de las Naciones Unidas |

## Limits

- The address that receives an upload accepts a request body of up to 100 MB. A larger upload receives HTTP 413. Every other address of the application keeps its limit of 1 MB.
- The application checks that the request comes from an administrator before it reads the body of an upload.
- The application writes an upload to a file in the runtime data directory. It does not hold the upload in memory.
- The application stores the upload only as the administrator sent it. Some publisher files are compressed. The application unpacks such a file only while it reads it. It never stores unpacked data.
- A file can unpack to 300 MB at most. The check of an upload stops with an error message when the file unpacks to more.
- When the import is confirmed, cancelled, or discarded, the application deletes the upload.
- A reverse proxy in front of the application must allow a request body of 100 MB for the upload address.
- An import does not change the `countries` table.
- A change in the database editor to a table of a dataset stays until the next import of the dataset replaces the table.
