| ID | 1.1.6 baseline e00df223 | candidate | completion s (base → cand) | stop s (cand) | CPU s in window | peak MiB, median of trials | requests | slowest stages, mean s per trial (cand) | note |
|---|---|---|---|---|---|---|---|---|---|
| pdf-01 | 3/3 | 3/3 | 1.42 → 1.45 (+2 %) | – | 0.49 → 0.46 | 82 → 82 | 2 | throttle 0.82, network 0.38, submit 0.13 |  |
| pdf-02 | 0/3 | 3/3 | – → 2.20 | – | 0.47 → 0.49 | 83 → 87 | 2 | network 1.57, throttle 0.32, submit 0.12 |  |
| pdf-03 | 3/3 | 3/3 | 5.19 → 5.11 (-2 %) | – | 3.98 → 4.00 | 128 → 128 | 2 | pdf_parse 2.76, throttle 0.76, network 0.70 |  |
| pdf-04 | 3/3 | 3/3 | 15.93 → 15.92 (-0 %) | – | 0.89 → 0.79 | 106 → 107 | 2 | throttle 14.87, network 0.49, pdf_parse 0.35 |  |
| pdf-05 | 3/3 | 3/3 | 1.81 → 1.80 (-1 %) | – | 0.57 → 0.64 | 87 → 88 | 2 | throttle 0.77, network 0.59, pdf_parse 0.25 |  |
| pdf-06 | 3/3 | 3/3 | 1.63 → 1.69 (+4 %) | – | 0.61 → 0.60 | 85 → 85 | 2 | throttle 0.81, network 0.56, pdf_parse 0.12 |  |
| pdf-07 | 0/3 | 0/3 | – → – | 1.35 | 0.39 → 0.42 | 72 → 73 | 2 | throttle 0.85, network 0.32, submit 0.13 | The site refused this request (HTTP 403). |
| pdf-08 | 0/3 | 0/3 | – → – | 1.49 | 0.20 → 0.36 | 73 → 72 | 2 | throttle 0.78, network 0.53, submit 0.13 | The site refused this request (HTTP 403). |
| pdf-09 | 0/3 | 0/3 | – → – | 1.33 | 0.35 → 0.43 | 71 → 72 | 2 | throttle 0.85, network 0.32, submit 0.12 | Nothing is published at this address (HTTP 404). |
| pdf-10 | 0/3 | 0/3 | – → – | 10.47 | 0.43 → 0.39 | 72 → 71 | 2 | throttle 9.76, network 0.54, submit 0.12 | Nothing is published at this address (HTTP 404). |
| pdf-11 | 0/3 | 0/3 | – → – | 1.58 | 0.49 → 0.51 | 83 → 85 | 2 | throttle 0.78, network 0.54, submit 0.12 | No exact match for “sample” in the text of the 1 page read. |
| pdf-12 | 3/3 | 3/3 | 2.11 → 2.09 (-1 %) | – | 0.95 → 0.97 | 95 → 97 | 2 | network 0.74, throttle 0.70, pdf_parse 0.50 |  |
| pdf-13 | 3/3 | 3/3 | 1.56 → 1.49 (-4 %) | – | 0.49 → 0.27 | 82 → 81 | 2 | throttle 0.80, network 0.46, submit 0.13 |  |
| pdf-14 | 0/3 | 0/3 | – → – | 15.17 | 0.40 → 0.39 | 69 → 70 | 1 | network 15.01, submit 0.12, navigation 0.00 | Public retrieval stopped (timeout). |
| pdf-15 | 3/3 | 3/3 | 4.76 → 4.61 (-3 %) | – | 2.65 → 2.73 | 118 → 119 | 2 | pdf_parse 1.71, network 1.66, throttle 0.54 |  |
| csv-01 | 3/3 | 3/3 | 1.61 → 1.56 (-3 %) | – | 0.70 → 0.62 | 149 → 137 | 2 | throttle 0.87, network 0.26, delivery 0.15 |  |
| csv-02 | 3/3 | 3/3 | 1.60 → 1.57 (-2 %) | – | 0.75 → 0.58 | 144 → 136 | 2 | throttle 0.79, network 0.40, delivery 0.15 |  |
| csv-03 | 3/3 | 3/3 | 1.67 → 1.76 (+6 %) | – | 0.71 → 0.76 | 143 → 137 | 2 | throttle 0.89, network 0.30, delivery 0.16 |  |
| csv-04 | 3/3 | 3/3 | 1.56 → 1.63 (+4 %) | – | 0.63 → 0.72 | 143 → 136 | 2 | throttle 0.88, network 0.28, delivery 0.18 |  |
| csv-05 | 3/3 | 3/3 | 1.64 → 1.64 (-0 %) | – | 0.70 → 0.62 | 142 → 137 | 2 | throttle 0.87, network 0.29, delivery 0.16 |  |
| csv-06 | 3/3 | 3/3 | 1.62 → 1.58 (-2 %) | – | 0.62 → 0.67 | 142 → 131 | 2 | throttle 0.87, network 0.27, delivery 0.17 |  |
| dev-chunked | 3/3 | 3/3 | 0.64 → 0.68 (+7 %) | – | 0.67 → 0.65 | 173 → 188 | 3 | delivery 0.39, submit 0.11, html_extract 0.11 |  |
| dev-dropped | 3/3 | 3/3 | 0.42 → 0.43 (+2 %) | – | 0.47 → 0.49 | 166 → 178 | 3 | delivery 0.15, submit 0.11, html_extract 0.11 |  |
| dev-filtered | 3/3 | 3/3 | 0.40 → 0.38 (-6 %) | – | 0.47 → 0.44 | 153 → 173 | 3 | delivery 0.12, html_extract 0.11, submit 0.11 |  |
| dev-follow | 3/3 | 3/3 | 0.39 → 0.38 (-1 %) | – | 0.42 → 0.43 | 168 → 180 | 4 | delivery 0.14, submit 0.11, html_extract 0.11 |  |
| dev-renamed | 3/3 | 3/3 | 0.39 → 0.42 (+7 %) | – | 0.43 → 0.43 | 161 → 179 | 3 | delivery 0.15, submit 0.12, html_extract 0.11 |  |
| dev-slow | 3/3 | 3/3 | 0.76 → 0.76 (+1 %) | – | 0.69 → 0.73 | 172 → 179 | 3 | network 0.26, delivery 0.23, html_extract 0.11 |  |
| pkt-ashton | 3/3 | 3/3 | 0.61 → 0.58 (-4 %) | – | 0.41 → 0.39 | 131 → 134 | 7 | network 0.21, pocket_http 0.16, html_extract 0.13 |  |
| pkt-cove | 0/3 | 3/3 | – → 0.65 | – | 0.58 → 0.80 | 179 → 198 | 7 | pocket_http 0.23, html_extract 0.20, delivery 0.14 |  |
| pkt-hillview | 3/3 | 3/3 | 0.41 → 0.39 (-6 %) | – | 0.41 → 0.39 | 131 → 138 | 7 | pocket_http 0.17, html_extract 0.12, network 0.01 |  |
| pkt-oakton | 3/3 | 3/3 | 0.40 → 0.37 (-9 %) | – | 0.40 → 0.37 | 131 → 133 | 7 | pocket_http 0.16, html_extract 0.12, network 0.01 |  |
| pkt-tilden | 0/3 | 3/3 | – → 0.39 | – | 0.42 → 0.39 | 131 → 136 | 8 | pocket_http 0.17, html_extract 0.13, network 0.02 |  |
| pkt-vail | 3/3 | 3/3 | 0.40 → 0.38 (-4 %) | – | 0.40 → 0.39 | 132 → 134 | 7 | pocket_http 0.17, html_extract 0.12, network 0.02 |  |
