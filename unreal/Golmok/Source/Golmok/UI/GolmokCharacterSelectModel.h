#pragma once

// Pure, header-only model of the character select screen (play plan P7): where the cursor starts, how Up / Down move it,
// which rows are on screen, and what Open / Up / Down / Confirm / Cancel do. No Unreal headers, no includes, no strings,
// no allocation. The screen (P8) keeps the roster (UGolmokCharacterSubsystem::GetRoster().Entries) and passes one
// availability flag per entry in roster order, the index of the current id and of the default id; the model returns row
// indices only, and the screen applies a chosen row through UGolmokCharacterSubsystem::SelectCharacter(Entries[Row].Id).
// tools/tests/test_ue_character_select_model.py compiles it with g++ / clang++ (-Wshadow -Wconversion, as
// test_ue_map_model.py) and cross-checks it against a Python mirror.
//
// Rows are int (TArray::Num() is int32). A Count of 0 or below means no rows. Available points at Count flags; it may be
// nullptr, and then no row is available. -1 means "no row".

namespace GolmokCharacterSelectModel
{
	/** True when Index is a row (0 <= Index < Count) whose entry is available. */
	inline bool IsSelectable(const bool* Available, int Count, int Index)
	{
		return Available != nullptr && Index >= 0 && Index < Count && Available[Index];
	}

	/** The first available row, or -1 when there is none. */
	inline int FirstAvailable(const bool* Available, int Count)
	{
		for (int Row = 0; Row < Count; ++Row)
		{
			if (IsSelectable(Available, Count, Row))
			{
				return Row;
			}
		}
		return -1;
	}

	/** Cursor when the screen opens: the current entry, else the default entry, else the first available row, else -1. */
	inline int InitialCursor(const bool* Available, int Count, int CurrentIndex, int DefaultIndex)
	{
		if (IsSelectable(Available, Count, CurrentIndex))
		{
			return CurrentIndex;
		}
		if (IsSelectable(Available, Count, DefaultIndex))
		{
			return DefaultIndex;
		}
		return FirstAvailable(Available, Count);
	}

	/**
	 * Cursor after one Up (Step < 0) or Down (Step > 0): the next available row in that direction, wrapping around at both
	 * ends and skipping unavailable rows - the cursor itself when it is the only available row. Only the sign of Step
	 * counts. Step 0 keeps a selectable cursor. A cursor that is not a row (below 0, or Count and above), and Step 0 on an
	 * unavailable row, give FirstAvailable. No available row gives -1.
	 */
	inline int MoveCursor(const bool* Available, int Count, int Cursor, int Step)
	{
		if (Cursor < 0 || Cursor >= Count || (Step == 0 && !IsSelectable(Available, Count, Cursor)))
		{
			return FirstAvailable(Available, Count);
		}
		if (Step == 0)
		{
			return Cursor;
		}
		int Row = Cursor;
		for (int Tried = 0; Tried < Count; ++Tried)
		{
			if (Step > 0)
			{
				Row = Row == Count - 1 ? 0 : Row + 1;
			}
			else
			{
				Row = Row == 0 ? Count - 1 : Row - 1;
			}
			if (IsSelectable(Available, Count, Row))
			{
				return Row;
			}
		}
		return -1;
	}

	/** The rows on screen: First .. First + Rows - 1. */
	struct Window
	{
		int First = 0;
		int Rows = 0;
	};

	/**
	 * Rows on screen for Count rows on a screen of MaxRows rows. Rows = the smaller of Count and MaxRows (0 when either is 0
	 * or below; then First is 0). First starts from PreviousFirst clamped to [0, Count - Rows] - the window never runs past
	 * either end - and then moves as little as possible to keep a cursor row inside. A cursor that is not a row moves
	 * nothing.
	 */
	inline Window VisibleWindow(int Count, int MaxRows, int Cursor, int PreviousFirst)
	{
		Window Result;
		const int Rows = Count < MaxRows ? Count : MaxRows;
		if (Rows <= 0)
		{
			return Result;
		}
		const int Last = Count - Rows;
		int First = PreviousFirst < 0 ? 0 : (PreviousFirst > Last ? Last : PreviousFirst);
		if (Cursor >= 0 && Cursor < Count)
		{
			if (Cursor < First)
			{
				First = Cursor;
			}
			else if (Cursor - First >= Rows)
			{
				First = Cursor - Rows + 1;
			}
		}
		Result.First = First;
		Result.Rows = Rows;
		return Result;
	}

	/** What the player did. Other values (a cast from an int) change nothing. */
	enum class Event : int
	{
		Open = 0,
		Up = 1,
		Down = 2,
		Confirm = 3,
		Cancel = 4,
	};

	/** The screen: open or closed, and the cursor row (-1 = none). */
	struct State
	{
		bool bOpen = false;
		int Cursor = -1;
	};

	/** One event's outcome: the next state, and the row whose entry to apply (-1 = apply nothing). */
	struct EventResult
	{
		State Next;
		int Apply = -1;
	};

	/**
	 * Open on a closed screen opens it with InitialCursor(CurrentIndex, DefaultIndex); on an open screen it changes
	 * nothing. Up / Down move the cursor (MoveCursor with -1 / +1). Confirm on a selectable cursor closes the screen and
	 * applies that row (also when it is the current entry - the screen decides whether to switch again); on any other
	 * cursor it changes nothing. Cancel closes the screen and applies nothing. A closed screen ignores Up, Down, Confirm and
	 * Cancel. The cursor is kept when the screen closes.
	 */
	inline EventResult HandleEvent(const bool* Available, int Count, const State& Current, Event In, int CurrentIndex, int DefaultIndex)
	{
		EventResult Result;
		Result.Next = Current;
		if (In == Event::Open)
		{
			if (!Current.bOpen)
			{
				Result.Next.bOpen = true;
				Result.Next.Cursor = InitialCursor(Available, Count, CurrentIndex, DefaultIndex);
			}
			return Result;
		}
		if (!Current.bOpen)
		{
			return Result;
		}
		if (In == Event::Up || In == Event::Down)
		{
			Result.Next.Cursor = MoveCursor(Available, Count, Current.Cursor, In == Event::Up ? -1 : 1);
		}
		else if (In == Event::Confirm)
		{
			if (IsSelectable(Available, Count, Current.Cursor))
			{
				Result.Next.bOpen = false;
				Result.Apply = Current.Cursor;
			}
		}
		else if (In == Event::Cancel)
		{
			Result.Next.bOpen = false;
		}
		return Result;
	}
}
