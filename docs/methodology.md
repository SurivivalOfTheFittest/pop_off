# Methodology

The index scores each tracked artist against the others that day. Rankings show the raw metric values. The score uses percentile ranks of those values. The published page is static documentation of the scoring rules. It does not change with each snapshot.

## What goes in

The score uses the inputs that actually contribute.

| Component | Configured weight | Raw value |
| --- | --- | --- |
| Streaming reach | 0.2632 | Daily streams and monthly listeners |
| Momentum | 0.2105 | Percent change in monthly listeners before the snapshot |
| Streams per listener | 0.2105 | Daily streams divided by monthly listeners |
| Song performance | 0.1579 | The larger of the recent single's streaming share and the biggest other lead song's streaming share |
| Catalogue engagement | 0.1053 | Share of streams left after the single and the biggest older track |
| TikTok sounds | 0.0526 | TikTok videos on singles from the past four calendar months |

These configured weights total 1.00. Unavailable components are excluded, and the remaining weights are rescaled to total 100%.

Each raw input is percentile-ranked among the tracked artists. Rank 1 is the lowest value. Ties take the minimum rank. The percentile is `100 * (rank - 1) / (n - 1)`. A component score is the average of its scored metric percentiles. The published score is the weighted average of the component scores. Chart rank follows that score, with ties kept when the scores match to 10 decimal places.

## Momentum

Momentum is the percent change in monthly listeners across the shared lookback before the snapshot. The start is the first listener day every tracked artist has. The end is the last such day strictly before the snapshot. The snapshot day's listeners are not used. Missing days are not imputed. If fewer than two complete days exist, momentum is blank and the component drops.

## Missing data handling

A raw metric is scored only when every tracked artist has a value. A component stays if at least one of its metrics is scored. Unavailable components are excluded, and the remaining weights are rescaled to total 100%. Missing values are not imputed. A blank stays blank.

TikTok sounds are conditional. On a collected day, an artist with no eligible single scores as no videos. An unread page drops the metric for everyone.

## Checks

Python writes the score. dbt rebuilds the same mart independently. A full score run stops if the two disagree by more than 0.0001, if the dbt build fails, if a Kworb page fails to parse, or if a configured single matches no track. Reloading a date replaces that partition. An equal-weight scheme is scored beside the published ranking to test how sensitive the rankings are to the choice of weights. It is a check, not the chart.

## Publishing

Daily `run` and `report` rewrite Rankings and Sounds. Methodology and About stay unchanged unless `python -m pop_off_queens static` is run on purpose. Shared images, fonts, and crop settings are left in place.
