# Watching the Marsh Disappear: Leeville, Louisiana from 1990 to 2025

## Background

RocaNews published a YouTube video titled "Inside Louisiana's Most Remote Bayous." They traveled deep into south Louisiana to "see what life is like there, and how disappearing marshland is changing the way of life that depends on it." During the video they document a town called Leeville. The few locals left in the area all mentioned how the marshlands are vanishing rapidly after each big storm.

Leeville sits near the southern end of Bayou Lafourche, on the road to Port Fourchon. Land loss in coastal Louisiana is well documented by the U.S. Geological Survey and others. Subsidence, storms, erosion, canal dredging and changes to how water and sediment move through the delta have all turned marsh into open water. I wanted to see whether that loss shows up clearly from space for this one small area. I also wanted to build something other people could reuse.

## Approach

I set out to visualize this statement using open source imagery analysis tools, including:

- **Landsat satellite imagery** from the U.S. Geological Survey (Collection 2, Level 2 surface reflectance). Landsat has photographed the same places every 16 days since the 1980s, so it covers the full span of time the locals described.
- **Microsoft Planetary Computer**, which hosts the Landsat archive for free with no account or API key. I searched it with `pystac-client` and loaded the images with `odc-stac`.
- **Python** with `numpy`, `rasterio` and `matplotlib` for the math, the file handling and the maps.

The study area is a box about 11 miles on a side (288 square kilometers, or 111 square miles) centered on Leeville. I compared two cloud-free images taken in the same season:

| | Date | Satellite |
|---|---|---|
| Before | November 17, 1990 | Landsat 5 |
| After | December 19, 2025 | Landsat 8 |

To measure water, I used the Modified Normalized Difference Water Index (MNDWI). It compares how much green light and shortwave infrared light each spot reflects. Water reflects some green light but almost no shortwave infrared, so water scores above zero and land scores below zero. I calculated the index for both dates and subtracted the 1990 value from the 2025 value. A positive result means a spot was more water than before. A negative result means it got drier. Clouds, cloud shadows and missing pixels were removed using the quality band that comes with each Landsat image.

## Findings

I found that a large share of the marsh around Leeville became open water between 1990 and 2025.

- About **50.5 square kilometers (19.5 square miles)** went from land to water.
- About **4.5 square kilometers (1.7 square miles)** went from water to land.
- That is a net gain of about **46 square kilometers (17.8 square miles)** of water, or about **16 percent of the study area**.
- Water went from covering about **51 percent** of the area in 1990 to about **67 percent** in 2025.

![Change in water index around Leeville, 1990 to 2025](../outputs/change_heatmap.png)

The loss is not spread evenly. It is concentrated in the marsh east and southeast of Bayou Lafourche and north of Leeville. In the 1990 image, that area is mostly solid marsh. In the 2025 image, it is broken into ponds and open water. The large bays to the west were already water in 1990, so they show little change.

Most of the land that was gained is man-made. The clearest example is the elevated LA-1 highway, which now crosses the marsh southeast of Leeville. Fill and pads near the town also show up as new land.

![True-color images of Leeville in 1990 and 2025](../outputs/before_after.png)

## What the Numbers Can and Cannot Say

These results support what the locals said about the marsh disappearing. They do not prove the second part of the statement, that the loss happens after each big storm. Several major hurricanes affected this area between my two dates, including Katrina and Rita in 2005, Gustav and Ike in 2008, and Ida in 2021, which made landfall near Port Fourchon. Two images taken 35 years apart show how much changed, but not when it changed or why. Testing the storm claim would take a series of images from before and after each storm.

There are a few other limits to keep in mind.

- **Two single days.** Marsh water levels change with the tide, the wind and recent rain. A higher or lower water level on either date could make the change look larger or smaller.
- **30 meter pixels.** Each Landsat pixel covers an area about the size of a baseball infield. Narrow channels and small ponds blur together.
- **Different sensors.** Landsat 5 and Landsat 8 see color slightly differently. Using surface reflectance products reduces this, but does not remove it.
- **Cloud mask errors.** In the 2025 image, the cloud mask mistook the bright concrete of the LA-1 highway for cloud in a few places. That is about 0.4 percent of the area, and it is shown in gray on the map.
- **Water, not causes.** The index shows where it got wetter. It cannot tell subsidence, erosion, storm damage or canal dredging apart.

The area figures are a rough estimate from a single threshold, not an official land loss number. For authoritative figures, the U.S. Geological Survey publishes land area change studies for coastal Louisiana.

## What Was Built

All of this lives in a small, reproducible GitHub repository called the **land change pipeline**. It has two parts.

**1. The Leeville case study.** One command (`make run`) downloads the two Landsat images, calculates the water index, and produces the maps and numbers in this report. The exact image IDs are saved in a single settings file (`config.yaml`), so running it again gives the same result every time. Changing the location, dates and labels in that file points it at a different place.

**2. A tool to compare any two images.** Anyone with two images of the same place can run one command (`make compare`) to get a change heatmap. It accepts GeoTIFFs as well as ordinary JPG and PNG images.

- **Georeferenced images** are lined up by their coordinates, even when the two files use different projections or resolutions.
- **Plain images** are resized to match, so they need to show the same view.

The tool evens out differences in brightness between the two images, measures how much each pixel's color changed, and picks a threshold for "changed" automatically. It writes a heatmap image, a GeoTIFF that opens in QGIS or ArcGIS, and a short summary. Sample images of Leeville are included so it runs right away. Run on those samples, it flags about 28 percent of the area as changed. That is higher than the water index result because it also picks up changes in water color, such as muddier water in the bays. That is why the case study uses the water index instead.

The repository also includes:

- Unit tests that run without internet access, plus an automatic test run on GitHub with every change
- Pinned software versions, so the same code runs the same way later
- Maps laid out like a printed reference map, with a locator inset, grid, legend, scale bar and data credits

## Next Steps

- **Test the storm claim directly.** Run the analysis on image pairs from just before and just after each major storm, and track water area year by year.
- **Average several images per period** to reduce the effect of tides and wind on any one day.
- **Add sharper imagery** for a close-up of Leeville itself, such as 1 meter aerial photos from the National Agriculture Imagery Program.

## Data Credits

- Landsat 5 and Landsat 8 imagery courtesy of the U.S. Geological Survey
- Imagery access through the Microsoft Planetary Computer
- Parish outlines from the U.S. Census Bureau
- Place locations from OpenStreetMap contributors
- Video: "Inside Louisiana's Most Remote Bayous," RocaNews
