// Amounts the way people write them. The lookup takes only digits before a point, so ".5 mg" would be read as 5 mg and "0,5 mg" as 5 mg.
// Everything that is typed, spoken or pasted passes here first.
export const amounts = text => String(text ?? '').replace(/(^|[\s(+/])\.(?=\d)/g, (_, before) => before + '0.').replace(/(?<![\d.,])0,(?=\d)/g, '0.');
