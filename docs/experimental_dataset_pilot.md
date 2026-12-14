# Milestone 9.5: experimental dataset pilot source verification

**Review date:** 2026-12-13  
**Decision:** No candidate met the source-linkage and measurement-provenance
threshold for acquisition. No archive was downloaded or added to the project.

## Review outcome

The existing experimental CSV inspection service is ready for an explicitly
configured source file, but this milestone requires a verified public dataset.
Candidate pages, DOI metadata, full-text publication metadata, repository
descriptions, access status, and reuse terms were checked. A source record
that describes a dataset as supporting a study is useful evidence, but it
does not resolve a conflicting data-availability citation in the publication.

No candidate was silently substituted. There is no dataset metadata record,
inspection report, or I-V plot for this milestone because selecting or
describing one as an acquired pilot would overstate what has been verified.

## Candidate assessment

| Candidate | Verified evidence | Unresolved issue | Decision |
| --- | --- | --- | --- |
| Nb-doped MoS2 p-n homojunction | The [Zenodo data record, DOI 10.5281/zenodo.15645758](https://zenodo.org/records/15645758), names the study, lists the authors, describes raw CSVs including I-V data, lists a 338,554-byte ZIP, and declares CC BY 4.0. The [published article](https://pmc.ncbi.nlm.nih.gov/articles/PMC12895215/) reports experimental electrical measurements and has DOI [10.1002/smll.202509043](https://doi.org/10.1002/smll.202509043). | The article's Data Availability Statement points to [Zenodo 15649350](https://zenodo.org/records/15649350), not 15645758. The former record is typed as a preprint and lists only `Manuscript_NDR_Avalanche.pdf` (2,731,921 bytes). Zenodo/DataCite metadata for 15645758 does not cite the journal DOI, while 15649350 is in a separate preprint DOI/version family. The title, overlapping authors, date, and dataset description strongly suggest a relationship, but do not reconcile the publication's conflicting record identifier. | **Do not acquire yet.** Ask the authors to confirm the intended dataset DOI and correct or explain the Data Availability Statement. |
| University of Pretoria LED I-V curves | The University of Pretoria Figshare record [10.25403/UPresearchdata.29116076.v2](https://doi.org/10.25403/upresearchdata.29116076.v2) is public and lists CC BY 4.0. Its [repository API record](https://api.figshare.com/v2/articles/29116076) lists the creator, `LED_Curves.xlsx` (32,247 bytes), and two additional workbooks. The description says that the LED workbook contains I-V curves of LEDs used as a converter load. | The record references Handle `2263/102582`, but the repository/Handle pages did not provide an inspectable publication record during this review. The repository description does not establish whether the LED curves are direct measurements, copied from datasheets, or generated, nor does it provide curve units or test conditions. Its file named `PV_MPPT_EXPERIMENTAL_RESULTS.xlsx` is not proof that the separate LED I-V workbook contains measured device data. | **Do not acquire yet.** Resolve the cited work and verify the origin and conditions of `LED_Curves.xlsx`. |
| MOSFET transfer-curve test data | DataCite identifies [10.57760/sciencedb.01ah7](https://doi.org/10.57760/sciencedb.01ah7) as test-derived MOSFET transfer curves with mobility/model-fit data. | DataCite describes the record as restricted access; no public downloadable files or reuse license were established. | **Unavailable; do not use.** |
| IRF620 NMOS GitHub project | The earlier [targeted dataset discovery report](targeted_experimental_dataset_discovery.md) records the project description and plotted output curves. | No separately documented raw-data archive, complete measurement conditions, independent model parameters, or reuse license were established. | **Not a verified public dataset.** |

### Why the MoS2 record mismatch blocks the pilot

The direct data record is promising for exploratory inspection: it states
that it contains experimental measurements and raw CSVs used in figures and
analysis, and the declared CC BY 4.0 license permits reuse subject to
attribution and license terms. The published article independently confirms
the device and that electrical measurements were performed.

However, the article's own statement says the supporting data are in Zenodo
record 15649350. That record identifies itself as a preprint and contains a
PDF manuscript, not the CSV archive. The separate dataset record 15645758
has the same study title and overlapping creators but does not provide a
publication DOI relation. Since the source-to-publication link is not
unambiguous, the archive is not treated as verified for this project. The
file was not downloaded.

If authors confirm the relationship, the MoS2 data would still be for
**exploratory** analysis, not direct validation of the current Shockley
implementation. The paper describes a thickness-modulated lateral junction
in Nb-doped MoS2 and reports low-temperature negative differential
resistance, avalanche behavior, and photodetection. These effects and this
2D device structure are outside the simple ideal diode model's assumptions.
The publication reports measurements using a Keysight B1500A at room
temperature under high vacuum and mentions low-temperature measurements, but
the archive columns, row-level units, sample identity, exact temperature
values, and parameter-to-curve mapping remain uninspected.

## Candidate-source references

- [Zenodo dataset record 15645758](https://zenodo.org/records/15645758)
- [DataCite metadata for DOI 10.5281/zenodo.15645758](https://api.datacite.org/dois/10.5281/zenodo.15645758)
- [Zenodo preprint record 15649350](https://zenodo.org/records/15649350)
- [DataCite metadata for DOI 10.5281/zenodo.15649350](https://api.datacite.org/dois/10.5281/zenodo.15649350)
- [Published article full text, PMCID PMC12895215](https://pmc.ncbi.nlm.nih.gov/articles/PMC12895215/)
- [Crossref metadata for DOI 10.1002/smll.202509043](https://api.crossref.org/works/10.1002/smll.202509043)
- [University of Pretoria dataset DOI 10.25403/UPresearchdata.29116076.v2](https://doi.org/10.25403/upresearchdata.29116076.v2)
- [University of Pretoria Figshare API record 29116076](https://api.figshare.com/v2/articles/29116076)
- [DataCite metadata for Science Data Bank DOI 10.57760/sciencedb.01ah7](https://api.datacite.org/dois/10.57760/sciencedb.01ah7)

## Acquisition and next action

No dataset archive or original measurement file was downloaded, altered, or
copied into the repository. No checksum, download date, file inventory, or
experimental-data metadata record was created; doing so for an unverified
candidate would misrepresent its provenance.

The next step is to request written clarification from the corresponding
authors of the MoS2 article about the correct data DOI and the relationship
between Zenodo records 15645758 and 15649350. In parallel, the University of
Pretoria record owner can be asked to identify the cited work at Handle
2263/102582 and confirm whether `LED_Curves.xlsx` contains direct
measurements, including units, device identity, and test conditions. Resume
acquisition only after at least one candidate has a verified publication or
research-record link, clear measured-versus-generated provenance, and
compatible reuse terms.

No changes were made to physics models, the UI, or the experimental-data
service.
