#pragma once

// Pure, header-only model of the WP-15b zone map (the Slate SGolmokMapWidget of WP-15 §5): zone markers from Zone Index
// bboxes, hit test, player marker and heading, pan / zoom view. No Unreal headers, no strings, no allocation: the widget
// keeps ids, display names and capture dates in its own arrays and matches them by index (ZoneInput i -> Marker i).
// Positions go through GolmokMapMath::LonLatToPixel: texture pixel (0, 0) = north-west corner, x east, y south.
// tools/tests/test_ue_map_model.py compiles it with g++ / clang++ (-Wshadow like UE's shadow-variable errors) and
// cross-checks it against a Python mirror.
//
// Units: "texture px" = pixels of the map texture, "view px" = widget-local pixels. Sizes the widget picks in view px
// (marker size, click radius) are passed in texture px, i.e. divided by ViewScale(), so markers keep their size on
// screen while zooming. The values themselves (marker size, radius, zoom limit) are 15b's choice, not this file's.
//
// Heading: yaw_deg is the area-ENU yaw (counter-clockwise from east; the save's YawDeg, GolmokTravelMath::UEYawToEnuYaw).
// The map treats area-ENU north as the texture's north. Meridian convergence (about 0.007 deg per km east of the area
// origin at latitude 37.56) is ignored: a basemap area is a few km across.

#include "Map/GolmokMapMath.h"

#include <cmath>
#include <cstddef>

namespace GolmokMapModel
{
	/** One Zone Index row as the map needs it: FGolmokZoneIndexEntry bbox plus flags the caller computes. */
	struct ZoneInput
	{
		double West = 0.0;  // bbox_wgs84[0]
		double South = 0.0; // bbox_wgs84[1]
		double East = 0.0;  // bbox_wgs84[2]
		double North = 0.0; // bbox_wgs84[3]
		bool bInterior = false;      // kind == interior: never a direct travel target (WP-15 §2)
		bool bVisited = false;       // the save's Visited[] has this zone
		bool bOutsideRegion = false; // another region, or no geo origin: listed, travel not supported (WP-15 §2)
	};

	/**
	 * Marker of ZoneInput Index. Rect in texture px, (X0, Y0) = north-west corner, grown to the minimum size. An invalid
	 * marker keeps Index and the caller flags bVisited / bCurrent; everything else is zero.
	 */
	struct Marker
	{
		int Index = -1;
		double X0 = 0.0;
		double Y0 = 0.0;
		double X1 = 0.0;
		double Y1 = 0.0;
		double Cx = 0.0;
		double Cy = 0.0;
		bool bValid = false;     // finite bbox with east >= west and north >= south on a valid texture, and finite corners and centre
		bool bOnTexture = false; // the rect meets the closed texture rectangle [0, Width] x [0, Height]
		bool bVisited = false;
		bool bCurrent = false;
		bool bTravelable = false; // valid, not interior, not outside the region
	};

	inline bool IsFinite4(double A, double B, double C, double D)
	{
		return std::isfinite(A) && std::isfinite(B) && std::isfinite(C) && std::isfinite(D);
	}

	/**
	 * A texture bbox LonLatToPixel accepts (GolmokMapMath::IsValid), finite, with a positive pixel size. A Web Mercator one
	 * also needs MercatorY(south) > MercatorY(north), a Mercator height above zero in double. It is zero when both ends lie
	 * beyond the same +-MaxMercatorLatDeg (MercatorY clamps them to one row) and when the bbox is so thin that MercatorY
	 * rounds both ends to one value (one ulp high at 37.5 deg); LonLatToPixel would divide by zero (NaN y).
	 */
	inline bool IsValidTexture(const GolmokMapMath::BBox& Tex, int Width, int Height, bool bMercator)
	{
		return IsFinite4(Tex.West, Tex.South, Tex.East, Tex.North) && GolmokMapMath::IsValid(Tex) && Width > 0 && Height > 0
			&& (!bMercator || GolmokMapMath::MercatorY(Tex.South) > GolmokMapMath::MercatorY(Tex.North));
	}

	/** Grows [Lo, Hi] around its middle to MinSize when it is narrower (per axis; a NaN or negative MinSize grows nothing). */
	inline void GrowSpan(double& Lo, double& Hi, double MinSize)
	{
		if (MinSize > Hi - Lo)
		{
			const double Mid = 0.5 * (Lo + Hi);
			Lo = Mid - 0.5 * MinSize;
			Hi = Mid + 0.5 * MinSize;
		}
	}

	inline Marker MakeMarker(const GolmokMapMath::BBox& Tex, int Width, int Height, bool bMercator, const ZoneInput& Zone, int InIndex,
		int CurrentIndex, double MinMarkerTexPx)
	{
		Marker M;
		M.Index = InIndex;
		M.bVisited = Zone.bVisited;
		M.bCurrent = InIndex == CurrentIndex;
		if (!IsValidTexture(Tex, Width, Height, bMercator) || !IsFinite4(Zone.West, Zone.South, Zone.East, Zone.North) || Zone.East < Zone.West
			|| Zone.North < Zone.South)
		{
			return M;
		}
		double X0 = 0.0;
		double Y0 = 0.0;
		double X1 = 0.0;
		double Y1 = 0.0;
		GolmokMapMath::LonLatToPixel(Tex, Width, Height, bMercator, Zone.West, Zone.North, X0, Y0);
		GolmokMapMath::LonLatToPixel(Tex, Width, Height, bMercator, Zone.East, Zone.South, X1, Y1);
		GrowSpan(X0, X1, MinMarkerTexPx);
		GrowSpan(Y0, Y1, MinMarkerTexPx);
		const double Cx = 0.5 * (X0 + X1);
		const double Cy = 0.5 * (Y0 + Y1);
		// Absurd but finite bboxes and textures, or an infinite MinMarkerTexPx, can give non-finite pixels (a bbox of
		// +-1e308, a zone off a texture 1e-310 deg wide, corners so far out that the centre overflows on one axis):
		// invalid like a non-finite bbox. A non-finite corner always makes the centre on its axis non-finite, so the
		// two centre terms decide alone; the corner terms are there for reading.
		if (!IsFinite4(X0, Y0, X1, Y1) || !std::isfinite(Cx) || !std::isfinite(Cy))
		{
			return M;
		}
		M.X0 = X0;
		M.Y0 = Y0;
		M.X1 = X1;
		M.Y1 = Y1;
		M.Cx = Cx;
		M.Cy = Cy;
		M.bValid = true;
		M.bOnTexture = M.X1 >= 0.0 && M.X0 <= static_cast<double>(Width) && M.Y1 >= 0.0 && M.Y0 <= static_cast<double>(Height);
		M.bTravelable = !Zone.bInterior && !Zone.bOutsideRegion;
		return M;
	}

	/** OutMarkers[i] = marker of Zones[i] for i < Count (the caller sizes OutMarkers, e.g. a TArray with Count elements). */
	inline void BuildMarkers(const GolmokMapMath::BBox& Tex, int Width, int Height, bool bMercator, const ZoneInput* Zones, std::size_t Count,
		int CurrentIndex, double MinMarkerTexPx, Marker* OutMarkers)
	{
		if (Zones == nullptr || OutMarkers == nullptr)
		{
			return;
		}
		for (std::size_t I = 0; I < Count; ++I)
		{
			OutMarkers[I] = MakeMarker(Tex, Width, Height, bMercator, Zones[I], static_cast<int>(I), CurrentIndex, MinMarkerTexPx);
		}
	}

	inline bool IsHittable(const Marker& M, bool bTravelableOnly) { return M.bValid && M.bOnTexture && (M.bTravelable || !bTravelableOnly); }

	/**
	 * Marker Index under texture point (Px, Py): among hittable markers, the one whose closed rect holds the point with the
	 * smallest area; if none, the one whose centre is nearest within RadiusTexPx (closed); else -1. Equal area or distance:
	 * the earlier marker. bTravelableOnly = true for a click / confirm (TravelToZone), false for hover info.
	 */
	inline int HitTest(const Marker* Markers, std::size_t Count, double Px, double Py, double RadiusTexPx, bool bTravelableOnly)
	{
		if (Markers == nullptr || !std::isfinite(Px) || !std::isfinite(Py))
		{
			return -1;
		}
		int Best = -1;
		double BestArea = 0.0;
		for (std::size_t I = 0; I < Count; ++I)
		{
			const Marker& M = Markers[I];
			if (IsHittable(M, bTravelableOnly) && Px >= M.X0 && Px <= M.X1 && Py >= M.Y0 && Py <= M.Y1)
			{
				const double Area = (M.X1 - M.X0) * (M.Y1 - M.Y0);
				if (Best < 0 || Area < BestArea)
				{
					Best = M.Index;
					BestArea = Area;
				}
			}
		}
		if (Best >= 0 || !(RadiusTexPx >= 0.0) || !std::isfinite(RadiusTexPx))
		{
			return Best;
		}
		const double R2 = RadiusTexPx * RadiusTexPx;
		double BestD2 = 0.0;
		for (std::size_t I = 0; I < Count; ++I)
		{
			const Marker& M = Markers[I];
			if (!IsHittable(M, bTravelableOnly))
			{
				continue;
			}
			const double Dx = Px - M.Cx;
			const double Dy = Py - M.Cy;
			const double D2 = Dx * Dx + Dy * Dy;
			if (D2 <= R2 && (Best < 0 || D2 < BestD2))
			{
				Best = M.Index;
				BestD2 = D2;
			}
		}
		return Best;
	}

	/** Degrees -> [0, 360). Non-finite -> 0 (as GolmokMapMath::LonLatToCell sends NaN to 0). */
	inline double Normalize360(double Deg)
	{
		if (!std::isfinite(Deg))
		{
			return 0.0;
		}
		double D = std::fmod(Deg, 360.0);
		if (D < 0.0)
		{
			D += 360.0;
		}
		if (D >= 360.0)
		{
			D -= 360.0;
		}
		return D;
	}

	/** Area-ENU yaw -> screen heading, clockwise from up, on a north-up map with square ground pixels: 90 - yaw. */
	inline double HeadingScreenDeg(double YawDegEnu) { return Normalize360(90.0 - YawDegEnu); }

	/**
	 * Same heading on this texture: one ground metre east / north at LatDeg in texture px, so a texture whose pixels are not
	 * square on the ground (an EPSG:4326 export, any W x H) still points the arrow along the ground direction. Equals
	 * HeadingScreenDeg when the pixels are square (a Web Mercator texture with W / H = (east - west) / (360 * (y(south) -
	 * y(north)))). Invalid texture, non-finite latitude or non-finite yaw: HeadingScreenDeg (0 for a non-finite yaw).
	 */
	inline double HeadingOnTextureDeg(const GolmokMapMath::BBox& Tex, int Width, int Height, bool bMercator, double LatDeg, double YawDegEnu)
	{
		const double CosLat = std::cos(GolmokMapMath::DegToRad(GolmokMapMath::ClampLat(LatDeg)));
		if (!IsValidTexture(Tex, Width, Height, bMercator) || !std::isfinite(LatDeg) || !std::isfinite(YawDegEnu) || !(CosLat > 0.0))
		{
			return HeadingScreenDeg(YawDegEnu);
		}
		const double PxPerEast = static_cast<double>(Width) / (Tex.East - Tex.West) / CosLat;
		double PxPerNorth = static_cast<double>(Height) / (Tex.North - Tex.South);
		if (bMercator)
		{
			const double Span = GolmokMapMath::MercatorY(Tex.South) - GolmokMapMath::MercatorY(Tex.North);
			PxPerNorth = static_cast<double>(Height) / Span / (360.0 * CosLat);
		}
		const double R = GolmokMapMath::DegToRad(YawDegEnu);
		return Normalize360(GolmokMapMath::RadToDeg(std::atan2(std::cos(R) * PxPerEast, std::sin(R) * PxPerNorth)));
	}

	struct PlayerMarker
	{
		double Px = 0.0;
		double Py = 0.0;
		double HeadingDeg = 0.0;
		bool bValid = false;     // valid texture, finite lon / lat and a finite pixel position; else all zero
		bool bOnTexture = false; // LonLatToPixel's inside test (closed bbox)
	};

	inline PlayerMarker BuildPlayer(const GolmokMapMath::BBox& Tex, int Width, int Height, bool bMercator, double LonDeg, double LatDeg, double YawDegEnu)
	{
		PlayerMarker P;
		if (!IsValidTexture(Tex, Width, Height, bMercator) || !std::isfinite(LonDeg) || !std::isfinite(LatDeg))
		{
			return P;
		}
		double Px = 0.0;
		double Py = 0.0;
		const bool bOn = GolmokMapMath::LonLatToPixel(Tex, Width, Height, bMercator, LonDeg, LatDeg, Px, Py);
		if (!std::isfinite(Px) || !std::isfinite(Py))
		{
			return P;
		}
		P.Px = Px;
		P.Py = Py;
		P.bOnTexture = bOn;
		P.HeadingDeg = HeadingOnTextureDeg(Tex, Width, Height, bMercator, LatDeg, YawDegEnu);
		P.bValid = true;
		return P;
	}

	/** Viewport size (view px) and texture size (texture px). */
	struct Frame
	{
		double ViewWidth = 0.0;
		double ViewHeight = 0.0;
		double TexWidth = 0.0;
		double TexHeight = 0.0;
	};

	/** Zoom 1 = the whole texture fits the viewport; (CenterPx, CenterPy) = texture px at the viewport centre. */
	struct View
	{
		double Zoom = 1.0;
		double CenterPx = 0.0;
		double CenterPy = 0.0;
	};

	inline bool IsValidFrame(const Frame& F)
	{
		return IsFinite4(F.ViewWidth, F.ViewHeight, F.TexWidth, F.TexHeight) && F.ViewWidth > 0.0 && F.ViewHeight > 0.0 && F.TexWidth > 0.0
			&& F.TexHeight > 0.0;
	}

	/** View px per texture px at zoom 1 (the smaller axis ratio: letterboxed on the other axis). 0 for an invalid frame. */
	inline double FitScale(const Frame& F)
	{
		if (!IsValidFrame(F))
		{
			return 0.0;
		}
		const double Sx = F.ViewWidth / F.TexWidth;
		const double Sy = F.ViewHeight / F.TexHeight;
		return Sx < Sy ? Sx : Sy;
	}

	/** View px per texture px at V.Zoom. */
	inline double ViewScale(const Frame& F, const View& V) { return FitScale(F) * V.Zoom; }

	/** Zoom into [1, MaxZoom]; NaN -> 1; MaxZoom below 1 or non-finite -> 1. */
	inline double ClampZoom(double Zoom, double MaxZoom)
	{
		const double Hi = (std::isfinite(MaxZoom) && MaxZoom > 1.0) ? MaxZoom : 1.0;
		if (!(Zoom >= 1.0))
		{
			return 1.0;
		}
		return Zoom > Hi ? Hi : Zoom;
	}

	inline View CenteredView(const Frame& F)
	{
		View V;
		V.CenterPx = 0.5 * F.TexWidth;
		V.CenterPy = 0.5 * F.TexHeight;
		return V;
	}

	inline bool TextureToView(const Frame& F, const View& V, double Tx, double Ty, double& OutSx, double& OutSy)
	{
		OutSx = 0.0;
		OutSy = 0.0;
		const double S = ViewScale(F, V);
		if (!std::isfinite(S) || !(S > 0.0))
		{
			return false;
		}
		OutSx = (Tx - V.CenterPx) * S + 0.5 * F.ViewWidth;
		OutSy = (Ty - V.CenterPy) * S + 0.5 * F.ViewHeight;
		return true;
	}

	inline bool ViewToTexture(const Frame& F, const View& V, double Sx, double Sy, double& OutTx, double& OutTy)
	{
		OutTx = 0.0;
		OutTy = 0.0;
		const double S = ViewScale(F, V);
		if (!std::isfinite(S) || !(S > 0.0))
		{
			return false;
		}
		OutTx = (Sx - 0.5 * F.ViewWidth) / S + V.CenterPx;
		OutTy = (Sy - 0.5 * F.ViewHeight) / S + V.CenterPy;
		return true;
	}

	/** Zoom by Factor about view point (Sx, Sy): the texture point under it stays under it. Does not clamp the centre. */
	inline View ZoomAt(const Frame& F, const View& V, double Sx, double Sy, double Factor, double MaxZoom)
	{
		double Tx = 0.0;
		double Ty = 0.0;
		if (!std::isfinite(Sx) || !std::isfinite(Sy) || !std::isfinite(Factor) || !(Factor > 0.0) || !ViewToTexture(F, V, Sx, Sy, Tx, Ty))
		{
			return V;
		}
		View Out;
		Out.Zoom = ClampZoom(V.Zoom * Factor, MaxZoom);
		const double S = FitScale(F) * Out.Zoom;
		Out.CenterPx = Tx - (Sx - 0.5 * F.ViewWidth) / S;
		Out.CenterPy = Ty - (Sy - 0.5 * F.ViewHeight) / S;
		return Out;
	}

	/** Drag by (Dx, Dy) view px: the texture moves with the cursor. Does not clamp the centre. */
	inline View Pan(const Frame& F, const View& V, double Dx, double Dy)
	{
		const double S = ViewScale(F, V);
		if (!std::isfinite(S) || !(S > 0.0) || !std::isfinite(Dx) || !std::isfinite(Dy))
		{
			return V;
		}
		View Out = V;
		Out.CenterPx = V.CenterPx - Dx / S;
		Out.CenterPy = V.CenterPy - Dy / S;
		return Out;
	}

	/** Centre on one axis: texture middle when the visible span covers the texture, else inside [Half, Size - Half]. */
	inline double ClampCenter(double Center, double HalfVisible, double TexSize)
	{
		if (2.0 * HalfVisible >= TexSize || !std::isfinite(Center))
		{
			return 0.5 * TexSize;
		}
		return Center < HalfVisible ? HalfVisible : (Center > TexSize - HalfVisible ? TexSize - HalfVisible : Center);
	}

	/** Zoom into [1, MaxZoom] and the viewport inside the texture (centred on an axis where the texture is smaller). */
	inline View ClampView(const Frame& F, const View& V, double MaxZoom)
	{
		if (!IsValidFrame(F))
		{
			return V;
		}
		View Out;
		Out.Zoom = ClampZoom(V.Zoom, MaxZoom);
		const double S = FitScale(F) * Out.Zoom;
		const double Hx = 0.5 * F.ViewWidth / S;
		const double Hy = 0.5 * F.ViewHeight / S;
		Out.CenterPx = ClampCenter(V.CenterPx, Hx, F.TexWidth);
		Out.CenterPy = ClampCenter(V.CenterPy, Hy, F.TexHeight);
		return Out;
	}
} // namespace GolmokMapModel
