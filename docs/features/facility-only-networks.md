# Networks with only public access facilities

The model cannot calculate results for a network whose only access technology is a public access facility. The application rejects such a network before it runs the model.

## The rule

- A location of a network can have access technologies. Each access technology has a number of sectors.
- A request gives the access technologies of a location and their numbers of sectors as two lists. The model pairs them by position. The model does not use a technology that has no number of sectors at its position.
- The application counts only the access technologies that the model uses.
- The application looks at the counted access technologies of all locations together.
- If the network has at least one counted access technology, and each of them is a public access facility, the application rejects the network.
- A location with no counted access technology does not change this result.
- The application identifies a public access facility by the technology family `PAF` in the `technology` reference table.
- A technology that the reference table does not hold is not a public access facility for this rule.
- The rule does not change how the application handles a network that has no counted access technology at any location.

## What the user receives

- The application answers the model request with HTTP 400.
- The message is: "A network needs at least one access technology other than a Public Access Facility."
- The application shows this message in place of the results.
- The rule applies to `/api/modeler` and to `/web/api/modeler`.
- The application applies the rule before it runs the model, and before it requests terrain, land-cover, population, or solar data. The user receives this answer and no other error for such a network.
