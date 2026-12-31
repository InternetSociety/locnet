# Variables in the model form

The model form shows the variables that a person sets for a network, and two values that the form calculates.

## The rows of the form

- The `defaults` reference table holds one row for each variable of the form.
- The form shows a row only when its category is not `na`.
- The `text` reference table holds the label of each variable, in English and Spanish. It also holds the description of each variable that has one. The element of the label is the name of the variable. The element of the description is the name of the variable followed by `_desc`.
- `/api/defaults` returns the rows of the `defaults` table whose category is not `na`.

## Which values the form shows

- A greyed-out row of the form is a read-only value. A person cannot edit it.
- The form does not have a read-only value that the model does not take and that no other field of the form changes.
- When a field of the form changes a read-only value, the form shows the result at once.

## Read-only values

The form has two read-only values. The form calculates each from other fields. The model takes both.

| Variable | Label | Calculation |
| --- | --- | --- |
| `users_per_household` | Users per household | `hh_size` × (1 − `paf_non_sub_use` ÷ 100) |
| `paf_usd_hour` | Charge for Public Access Facilities use | `hh_income_week` × `paf_facilities_charge` ÷ 100 |

The form rounds each result to two decimal places.

## Area and households

- A network has one or more locations. Each location has a radius and a number of households. The number of households is a number that the person enters for the location, or the number that the model calculates from population data.
- The model calculates the area of the network from the locations. The area is the sum of π × radius² over the locations. The result of the model holds this area as `area_sqkm`.
- The form has no row for the area of the network, and no row for the total number of households. A model request does not hold them.

## Debt

- The model does not take the proportion of the capital that debt funds as an input.
- The form has no row for this proportion. A model request does not hold it.

## Values that the application ignores

A model request or a saved model file can hold `area_sqkm`, `households_total`, or `debt_proportion`. The application accepts the request or the file, and ignores these three values.
