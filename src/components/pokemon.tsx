import { useMemo } from 'react';
import {
    MaterialReactTable,
    useMaterialReactTable,
    type MRT_ColumnDef,
} from 'material-react-table';
import useBaseUrl from '@docusaurus/useBaseUrl';

import setsJson from '@site/src/data/setData.json';
import battlesJson from '@site/src/data/battleData.json';
//example data type

//nested data is ok, see accessorKeys in ColumnDef below



type BattleRaw = {
    trainerName: string;
    trainerClass: string;
    timestamp: string;
    log?: string;
    pokemon: { species: string; sets: string[] }[];
};

type Battle2 = {
    trainerName: string;
    trainerClass: string;
    timestamp: string;
    log?: string;
    pokemon: Pokemon[];
};

type Pokemon = {
    species: string;
    sets: PokemonSet[];
};

type PokemonSet = {
    setName: string;
    species: string;
    setNumber: number;
    nature: string;
    item: string;
    move1: string;
    move2: string;
    move3: string;
    move4: string;
    EVs: string;
    tier: string;
};

const sets: PokemonSet[] = setsJson;
const data: BattleRaw[] = battlesJson;

const pokemonSetMap2 = new Map(
    sets.map((set) => [set.setName, set])
);

const tableData2: Battle2[] = data.map((battle) => ({
    ...battle,
    pokemon: battle.pokemon.map((pokemon) => ({
        ...pokemon,
        sets: pokemon.sets
            .map((setName) => pokemonSetMap2.get(setName))
            .filter((set): set is PokemonSet => set !== undefined),
    })),
}));


const TowerTable = ({ video }: { video?: string | string[] }) => {
    const logBase = useBaseUrl('/');
    const tableData = useMemo(
        () => {
            if (!video) return tableData2;
            const ids = Array.isArray(video) ? video : [video];
            return tableData2.filter((battle) =>
                ids.some((id) => battle.timestamp.includes(id)));
        },
        [video],
    );
    //should be memoized or stable
    const columns = useMemo<MRT_ColumnDef<Battle2>[]>(
        () => [
            {
                accessorKey: 'trainerClass', //access nested data with dot notation
                header: 'Trainer Class',
                size: 150,
            },
            {
                accessorKey: 'trainerName', //access nested data with dot notation
                header: 'Trainer Name',
                size: 150,
            },
            {
                accessorFn: (row) =>
                    row.pokemon[0]?.sets.map((set) => set.setName).join(' '),
                id: 'lead',
                header: 'Lead',
                size: 150,
            },
            {
                accessorFn: (row) =>
                    row.pokemon[0]?.sets.map((set) => set.item).join(' | '),
                id: 'leadItems',
                header: 'Lead Item',
                size: 150,
            },
            {
                accessorFn: (row) =>
                    row.pokemon[0]?.sets.map((set) => ([set.move1, set.move2, set.move3, set.move4].join(', '))).join(' | '),
                id: 'leadMoves',
                header: 'Lead Moves',
                size: 150,
            },
            {
                accessorFn: (row) =>
                    row.pokemon[1]?.sets.map((set) => set.setName).join(' '),
                id: 'second',
                header: 'Second',
                size: 150,
            },
            {
                accessorFn: (row) =>
                    row.pokemon[1]?.sets.map((set) => set.item).join(' || '),
                id: 'secondItems',
                header: 'Second Item',
                size: 150,
            },
            {
                accessorFn: (row) =>
                    row.pokemon[1]?.sets.map((set) => ([set.move1, set.move2, set.move3, set.move4].join(', '))).join(' || '),
                id: 'secondMoves',
                header: 'Second Moves',
                size: 150,
            },
            {
                accessorFn: (row) =>
                    row.pokemon[2]?.sets.map((set) => set.setName).join(' '),
                id: 'third',
                header: 'Third',
                size: 150,
            },
            {
                accessorFn: (row) =>
                    row.pokemon[2]?.sets.map((set) => set.item).join(' || '),
                id: 'thirdItems',
                header: 'Third Item',
                size: 150,
            },
            {
                accessorFn: (row) =>
                    row.pokemon[2]?.sets.map((set) => ([set.move1, set.move2, set.move3, set.move4].join(', '))).join(' || '),
                id: 'thirdMoves',
                header: 'Third Moves',
                size: 150,
            },
            {
                accessorKey: 'timestamp',
                header: 'Timestamp',
                enableGlobalFilter: false,
                Cell: ({ cell }) => {
                    const url = cell.getValue<string>()

                    const seconds = new URL(url).searchParams.get('t');

                    return (
                        <a
                            href={url}
                            target="_blank"
                            rel="noopener noreferrer"
                        >
                            {seconds}s
                        </a>
                    );
                },
            },
            {
                accessorKey: 'log',
                header: 'Battle Log',
                enableGlobalFilter: false,
                Cell: ({ cell }) => {
                    const log = cell.getValue<string | undefined>();
                    if (!log) return null;
                    return (
                        <a
                            href={`${logBase}${log}`}
                            target="_blank"
                            rel="noopener noreferrer"
                        >
                            Log
                        </a>
                    );
                },
            },
        ],
        [logBase],
    );

    const table = useMaterialReactTable({
        columns,
        data: tableData, //data must be memoized or stable (useState, useMemo, defined outside of this component, etc.)
        enableRowNumbers: true,
        rowNumberDisplayMode: 'original',
        enableColumnFilterModes: true,
        initialState: {
            columnVisibility: {
                second: false,
                secondItems: false,
                secondMoves: false,
                third: false,
                thirdItems: false,
                thirdMoves: false,
            },
        },
    });

    return <MaterialReactTable table={table} />;
};

export default TowerTable;